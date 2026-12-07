"""One isolated session per run. No browser or server work on the timing thread."""
import json
import multiprocessing as mp
import runpy
import sys
import threading
import traceback
from pathlib import Path
from panel_model import ROOT, MODES, STUDIO, LOGS, uses_view, configs
from dancelab.session import Session
from dancelab.config import Cfg
from dancelab.dcc import DCC
from dancelab.motion import MotionDetector
from dancelab.util import log

def worker(name, values, target, preview, token, events, cancel, advance, blackout):
    mock = target == 'Rehearsal'
    session = detector = fake = camera = None
    finished = threading.Event()
    parent = mp.parent_process()

    def monitor():
        while not finished.wait(.14):
            if parent and not parent.is_alive():
                blackout.set()
                cancel.set()
            if cancel.is_set():
                return
            det = session.detector if session else detector
            if det:
                events.put(dict(score=round(det.score,2), image=det._last_bytes,
                                paused=det.paused, stalled=det.stalled()))
            if session and session.engine.send_errors:
                events.put(dict(error='DMX transmission failed. Check the fixture and cable.'))
                blackout.set()
                cancel.set()

    def take(prompt):
        advance.clear()
        events.put(dict(waiting=prompt.split(':')[0].strip(' >\n')))
        while not cancel.is_set():
            if advance.wait(.1):
                events.put(dict(waiting=''))
                return ''
        return 'q'

    try:
        threading.Thread(target=monitor,daemon=True).start()
        if preview:
            if mock:
                from dancelab.mock import MockDCC
                fake = MockDCC(str(LOGS/'panel_preview')).start()
            camera = DCC(fake.url if fake else STUDIO['dcc']['url'])
            camera.ping()
            camera.liveview_start()
            opts = {k[7:]:v for k,v in values.items() if k.startswith('motion.')}
            detector = MotionDetector(camera,Cfg({'method':'difference',**opts}))
            detector.start()
            events.put(dict(ready=True))
            cancel.wait()
            return

        script = ROOT / f'{MODES.index(name)+1:02}_{name}.py'
        loop = runpy.run_path(str(script),init_globals={'input':take})['loop']
        sys.argv = [str(script)]
        if mock:
            sys.argv.append('--mock')
        elif target=='Camera only':
            sys.argv.append('--no-dmx')
        overrides = dict(values)
        live = uses_view(name,values)
        if live:
            overrides['camera.capture_command']='liveview_capture'
            overrides['trigger.show_meter']=False
        for key,val in overrides.items():
            sys.argv.extend(['--set',key+'='+json.dumps(val,ensure_ascii=False)])
        if cancel.is_set():
            return
        session = Session(name+'_'+token,name+'.toml',needs_liveview=live)
        session.cancel = cancel
        session.engine.blackout = blackout
        threading.current_thread().dance_cancel = cancel
        folder = session.mock.settings['session.folder'] if mock else configs[name]['folder']
        base = Path(session.log_base)
        base.with_suffix('.json').write_text(json.dumps(dict(name=name,target=target,folder=folder,values=values)),encoding='utf8')
        events.put(dict(log=base.name,dmx=target=='Camera + DMX'))
        if cancel.is_set():
            return
        session.setup()
        if not mock and not session.dcc.get_exposure_seconds():
            raise ValueError('No camera shutter reading. Check DigiCamControl.')
        if not mock and Path(session.dcc.session_folder()) != Path(folder):
            raise ValueError('DigiCamControl did not select the requested output folder. Check Save to PC.')
        events.put(dict(ready=True,exposure=session.exposure_s))
        if not cancel.is_set():
            loop(session)
    except KeyboardInterrupt:
        log.info('Session interrupted')
    except BaseException as exc:
        events.put(dict(error=str(exc) if not isinstance(exc,SystemExit) else 'Setup failed. Check console output and session log.'))
        log.error(traceback.format_exc())
    finally:
        if session and session.engine.running:
            try:
                session.close()
            finally:
                if session.engine.running:
                    session.engine.stop()
        if detector:
            detector.stop()
        if camera:
            camera.liveview_stop()
        if fake:
            fake.stop()
        finished.set()

