"""Run with py control_panel.py. The server listens only on loopback."""
import argparse
import csv
import io
import json
import multiprocessing as mp
import re
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Empty
from urllib.parse import urlsplit, parse_qs

from panel_model import ROOT, STUDIO, LOGS, configs, validate, timeline
from panel_worker import worker
from dancelab import profiles
from panel_model import uses_view
from dancelab.dcc import DCC

PRESETS = ROOT/'panel_presets.json'
TARGETS = ['Rehearsal','Camera only']
if STUDIO['dmx']['enabled']:
    TARGETS.append('Camera + DMX')
LOCK = threading.RLock()
state = dict(active=False,log='',error='',ready=False)
process = None
image = None
heartbeat = 0

def start(name,values,target,preview):
    global process, events, cancel, advance, blackout, heartbeat, image
    if state['active'] or target not in TARGETS:
        raise ValueError('Stop the active session first.')
    if not preview and target != TARGETS[0]:
        if profiles.apply({'timing':{}})['camera_profile'] != STUDIO['camera_profile']:
            raise ValueError('Camera profile changed. Restart the console.')
        if target=='Camera + DMX':
            profiles.require(STUDIO, profiles.LIVE if uses_view(name,values) else profiles.NORMAL)
    if not preview and target != TARGETS[0] and name=='chrono_takes':
        folder = Path(configs[name]['folder'])
        first = values['take.first_take']
        for p in folder.glob('Take*'):
            if p.name[4:].isdigit() and int(p.name[4:])>=first and (not values['take.takes'] or int(p.name[4:])<first+values['take.takes']):
                raise ValueError(f'{p.name} already exists. Choose a new first take or limit the take count.')
    events, cancel, advance, blackout = mp.Queue(), mp.Event(), mp.Event(), mp.Event()
    token = secrets.token_hex(4)
    process = mp.Process(target=worker,args=(name,values,target,preview,token,events,cancel,advance,blackout))
    process.start()
    heartbeat = time.monotonic()
    image = None
    state.clear()
    state.update(active=True,ready=False,preview=preview,name=name,values=values,target=target,
                 log='',error='',waiting='',started=time.time(),token=token,stopping=False)

def stop(dark):
    if state['active']:
        if dark:
            blackout.set()
            state['dark']=True
        cancel.set()
        state['stopping']=True

def supervise():
    global image
    while True:
        time.sleep(.06)
        with LOCK:
            if not state['active']:
                continue
            ended = not process.is_alive()
            while True:
                try:
                    update = events.get_nowait()
                except Empty:
                    break
                if 'image' in update:
                    image = update.pop('image')
                state.update(update)
            if ended:
                process.join()
                events.close()
                if process.exitcode and not state['error']:
                    state['error']='Worker exited unexpectedly. Verify lights and camera.'
                state.update(active=False,ready=False,waiting='',ended=time.time())
                image = None
            elif time.monotonic()-heartbeat>15:
                stop(True)
                state['error']='Console connection lost for 15 s. Blackout requested.'

def presets():
    return json.loads(PRESETS.read_text(encoding='utf8')) if PRESETS.exists() else {}

def check():
    from serial.tools.list_ports import comports
    port = STUDIO['dmx']['port']
    result = dict(port=port,usb=bool(port) and any(p.device.lower()==port.lower() for p in comports()),dcc=False,camera=False)
    try:
        d = DCC(STUDIO['dcc']['url'],1.5)
        d.ping()
        result['dcc']=True
        result['camera']=bool(d.get_exposure_seconds())
    except Exception as exc:
        result['message']=str(exc)
    return result

def api(action,data):
    global heartbeat
    if action=='check':
        if state['active']:
            raise ValueError('Check devices between sessions.')
        return check()
    with LOCK:
        if action=='state':
            heartbeat=time.monotonic()
            return state.copy()
        if action=='init':
            return dict(configs=configs,presets=presets(),profile=STUDIO['camera_profile']['name'],dmx=STUDIO['dmx']['enabled'],port=STUDIO['dmx']['port'])
        if action in ('stop','blackout','advance'):
            if data.get('token')!=state.get('token'):
                raise ValueError('Session changed. Refresh first.')
            if action=='advance':
                if state.get('waiting') and state['active']:
                    advance.set()
                    state['waiting']=''
            else:
                stop(action=='blackout')
            return {}
        name=data['name']
        values=validate(name,data['values'])
        if action=='timeline':
            return timeline(name,values)
        if action=='start':
            target=data['target']
            if target!='Rehearsal' and data.get('confirm')!=target:
                raise ValueError('Confirm hardware use.')
            start(name,values,target,bool(data['preview']))
            return state.copy()
        if action in ('save','delete'):
            key=data['key'].strip()
            if not key or len(key)>60 or key in ('__proto__','constructor','prototype'):
                raise ValueError('Choose a name of 1–60 characters.')
            saved=presets()
            group=saved.setdefault(name,{})
            if action=='save':
                group[key]=values
            else:
                group.pop(key,None)
            tmp=PRESETS.with_suffix('.tmp')
            tmp.write_text(json.dumps(saved,indent=2),encoding='utf8')
            tmp.replace(PRESETS)
            return saved
        raise ValueError('Unknown action')

def history():
    return [p.stem for p in sorted(LOGS.glob('*.csv'),key=lambda p:p.stat().st_mtime,reverse=True)
            if any(p.stem.startswith(n+'_') for n in configs)]

def review(key,frame=None):
    if not re.fullmatch(r'[a-z0-9_]+',key) or not any(key.startswith(n+'_') for n in configs):
        raise ValueError('Unknown session')
    base=LOGS/key
    with base.with_suffix('.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    if frame is None:
        log=base.with_suffix('.log')
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-12000))
            return dict(rows=rows,log=f.read().decode('utf8','replace'))
    row=rows[int(frame)]
    file=Path(row['file']).name
    if not file.lower().endswith(('.jpg','.jpeg','.png')):
        raise ValueError('No JPG for this frame')
    name=next(n for n in configs if key.startswith(n+'_'))
    folder=Path(configs[name]['folder'])
    meta=base.with_suffix('.json')
    if meta.exists():
        folder=Path(json.loads(meta.read_text(encoding='utf8'))['folder'])
    if re.fullmatch(r'Take[0-9]+',row['trigger']):
        folder=folder/row['trigger']
    from PIL import Image, ImageOps
    with Image.open(folder/file) as im:
        im.thumbnail((1600,1200))
        buf=io.BytesIO()
        ImageOps.exif_transpose(im).convert('RGB').save(buf,'JPEG',quality=90)
        return buf.getvalue()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,value,mime='application/json',code=200):
        if not isinstance(value,bytes):
            value=json.dumps(value).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(value)))
        self.end_headers()
        self.wfile.write(value)

    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:
            return self.send_error(403)
        url=urlsplit(self.path)
        q=parse_qs(url.query)
        try:
            if url.path in ('/','/guide'):
                path='panel.html' if url.path=='/' else 'panel_guide.html'
                return self.reply((ROOT/path).read_bytes(),'text/html; charset=utf-8')
            if url.path=='/history':
                return self.reply(history())
            if url.path=='/review':
                return self.reply(review(q['id'][0]))
            if url.path=='/frame':
                return self.reply(review(q['id'][0],q['index'][0]),'image/jpeg')
            if url.path=='/live' and image:
                return self.reply(image,'image/jpeg')
            if url.path=='/csv' and q['id'][0] in history():
                return self.reply((LOGS/(q['id'][0]+'.csv')).read_bytes(),'text/csv')
            self.send_error(404)
        except (KeyError,ValueError,OSError,IndexError) as exc:
            self.reply(dict(error=str(exc)),code=404)

    def do_POST(self):
        if (self.headers.get('Host')!=self.server.host or
            self.headers.get('Origin')!='http://'+self.server.host or
            self.headers.get('Content-Type')!='application/json'):
            return self.send_error(403)
        try:
            length=int(self.headers['Content-Length'])
            if not 0<length<65536:
                raise ValueError('Invalid request length')
            result=api(self.path.removeprefix('/api/'),json.loads(self.rfile.read(length)))
            self.reply(result)
        except Exception as exc:
            self.reply(dict(error=str(exc)),code=400)

if __name__=='__main__':
    mp.freeze_support()
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8766)
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        server.host='127.0.0.1:'+str(server.server_port)
        threading.Thread(target=supervise,daemon=True).start()
        url='http://'+server.host
        print('DanceLab',url,flush=True)
        if not args.no_browser:
            webbrowser.open_new_tab(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            with LOCK:
                stop(True)
            while state['active']:
                time.sleep(.1)

