"""Offline integration checks. Starts only mock sessions on a running console."""
import json
import sys
import time
from urllib.request import Request, urlopen

url='http://127.0.0.1:'+str(int(sys.argv[1]) if len(sys.argv)>1 else 8766)

def call(path,**kw):
    req=Request(url+'/'+path,json.dumps(kw).encode() if path.startswith('api/') else None,
                {'Origin':url,'Content-Type':'application/json'})
    with urlopen(req,timeout=8) as response:
        return json.load(response) if response.headers.get_content_type()=='application/json' else response.read()

def wait(token,condition,seconds=25):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        s=call('api/state')
        assert s['token']==token and not s['error'],s
        if condition(s):
            return s
        time.sleep(.2)
    raise AssertionError(s)

if __name__=='__main__':
    assert not call('api/state')['active']
    configs=call('api/init')['configs']
    for name,c in configs.items():
        v=c['defaults'].copy()
        v['run.max_frames']=1
        if name=='chrono_takes':
            v['take.frames']=1
        if name in ('big_move','freeze_pose'):
            v['motion.method']='greenscreen'
        assert len(call('api/timeline',name=name,values=v)['samples'])==400
        s=call('api/start',name=name,values=v,target='Rehearsal',preview=False)
        token=s['token']
        try:
            if name=='chrono_takes':
                wait(token,lambda s:s['waiting'])
                call('api/advance',token=token)
            s=wait(token,lambda s:not s['active'])
            r=call('review?id='+s['log'])
            assert len(r['rows'])==1 and r['rows'][0]['status']=='ok',r
            assert call('frame?id='+s['log']+'&index=0').startswith(b'\xff\xd8')
            print(name,'OK',flush=True)
        finally:
            call('api/blackout',token=token)
    for preview in (True,False):
        s=call('api/start',name='pixilation',values=configs['pixilation']['defaults'],target='Rehearsal',preview=preview)
        token=s['token']
        wait(token,lambda s:s['ready'] and (not preview or 'score' in s))
        if preview:
            assert call('live').startswith(b'\xff\xd8')
        call('api/stop' if preview else 'api/blackout',token=token)
        wait(token,lambda s:not s['active'])
    print('Preview, stop and blackout OK')

