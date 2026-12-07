"""Console controls and validation shared by the local server and worker."""
import json
import math
from pathlib import Path
from dancelab import profiles
from dancelab.config import load_toml
from dancelab.programs import build_program, SoftStrobe, Steady
from dancelab.util import parse_shutter

ROOT = Path(__file__).resolve().parent
STUDIO = profiles.apply(load_toml(ROOT / 'studio.toml'))
LOGS = ROOT / STUDIO['logging']['log_dir']
MODES = 'pixilation beat_lock big_move freeze_pose motion_bend strobe_echo chrono_takes'.split()
PROGRAMS = 'rear_burst front_burst comet_in comet_out continuous sweep pulse_trail'.split()
# Each numeric field specifies minimum, maximum and increment.
motion = {'motion.method':['difference','greenscreen'], 'motion.pixel_threshold':[1,255,1]}
trigger = {'trigger.mode':['interval','motion'], 'trigger.interval_s':[.1,120,.1],
           'trigger.threshold':[.1,100,.1], **motion}
level = [0,1,.01]
fields = [
 {'timing.interval_s':[.1,120,.1], 'cue.enabled':[False,True], 'cue.lead_s':[0,5,.05],
  'light.level_cycle':'levels','light.sync':['window','inside']},
 {'music.bpm':[20,300,.1],'capture.every_beats':[1,64,1],'music.audio_file':'wav',
  'music.first_beat_s':[0,600,.001],'capture.offset_beats':[0,63,1],
  'music.beats_per_bar':[1,16,1],'music.start_bar':[1,9999,1],'music.end_bar':[0,9999,1],
  'music.audio_latency_ms':[-1000,1000,1],'light.pulse_all_beats':[False,True],
  'light.downbeat_level':level,'light.beat_level':level},
 {'trigger.threshold':[.1,100,.1],'trigger.cooldown_s':[0,10,.05],
  'trigger.burst_frames':[1,20,1],'trigger.burst_interval_s':[.1,10,.05], **motion,'light.level':level},
 {'trigger.move_threshold':[.1,100,.1],'trigger.still_threshold':[0,100,.1],
  'trigger.hold_s':[.05,5,.05],'trigger.min_move_s':[0,5,.05],
  'trigger.require_move':[False,True], **motion,'light.level':level},
 {'light.program':PROGRAMS, **trigger,'light.trail_level':level,'light.burst_level':level,
  'light.burst_ms':[25,1000,1],'light.ramp_low':level,'light.ramp_high':level,
  'light.ramp_curve':['linear','ease_in','ease_out','smooth','exp'],'light.level':level,
  'light.sweep_order':['AB','BA'],'light.pulse_hz':[1,20,1],'light.pulse_ms':[25,200,1]},
 {'echo.echoes':[0,32,1],'echo.pulse_ms':[25,200,1], **trigger,'echo.level':level,
  'echo.base_level':level,'echo.source':['software','fixture'],'echo.hz':[1,20,1],
  'echo.fixture_strobe_value':[0,255,1]},
 {'take.frames':[1,500,1],'take.frame_interval_s':[.1,60,.1],'take.first_take':[1,9999,1],
  'take.takes':[0,999,1],'take.between':['enter','auto'],'take.pause_s':[0,120,.5],
  'light.mode':['hold','window'],'light.countdown_blinks':[0,10,1],'light.level':level}
]
configs = {}
for name, spec in zip(MODES,fields):
    cfg = load_toml(ROOT / 'configs' / (name+'.toml'))
    spec.update({'camera.shutter':['1/1000','1/500','1/250','1/200','1/125','1/60','1/30','1/15','1/8','1/4','0.5','1','2','3','4'],
                 'camera.iso':['100','200','400','800','1600','3200','6400'],
                 'run.max_frames':[0,10000,1],'run.max_minutes':[0,600,.1]})
    defaults = {k:cfg[s][f] for k in spec for s,f in [k.split('.')]}
    configs[name] = dict(spec=spec, defaults=defaults, folder=cfg['session']['folder'])

def validate(name, values):
    config = configs[name]
    if values.keys() != config['spec'].keys():
        raise ValueError('Settings changed. Reload the console.')
    for k,r in config['spec'].items():
        x = values[k]
        if r == 'levels':
            ok = isinstance(x,list) and 0<len(x)<=64 and all(type(i) in (float,int) and 0<=i<=1 for i in x)
        elif r == 'wav':
            ok = isinstance(x,str) and (not x or (x.lower().endswith('.wav') and (ROOT/x).is_file()))
        elif type(r[0]) in (int,float):
            ok = type(x) in (int,float) and math.isfinite(x) and r[0]<=x<=r[1] and (r[2]!=1 or int(x)==x)
        else:
            ok = any(type(x)==type(y) and x==y for y in r)
        if not ok:
            raise ValueError('Check '+k)
    if name=='freeze_pose' and values['trigger.require_move'] and values['trigger.move_threshold']<=values['trigger.still_threshold']:
        raise ValueError('Still threshold must be below the move threshold.')
    return values

def uses_view(name,v):
    return name in ('big_move','freeze_pose') or v.get('trigger.mode')=='motion'

def timeline(name,v):
    live = uses_view(name,v)
    timing = STUDIO['timing']
    jitter = timing['liveview_jitter_ms' if live else 'jitter_ms']
    latency = timing['liveview_latency_ms' if live else 'shutter_latency_ms']
    margin = jitter + timing['window_extra_ms']
    exp = 1000*parse_shutter(v['camera.shutter'])
    inside = name in ('strobe_echo','motion_bend') or v.get('light.sync')=='inside'
    duration = exp + (-2 if inside else 2)*margin
    warnings = []
    if duration<30:
        warnings.append('Exposure too short for inside sync. Choose a slower shutter.')
    duration = max(30,duration)
    gap = v.get('timing.interval_s') or v.get('take.frame_interval_s') or v.get('trigger.interval_s')
    if name=='beat_lock':
        gap = 60*v['capture.every_beats']/v['music.bpm']
        warnings.append('Check beat alignment with your camera.')
    mode = profiles.LIVE if live else profiles.NORMAL
    cycle = STUDIO['camera_profile'].get(mode)
    if not cycle:
        warnings.append('Uncalibrated. Timing is illustrative. Run Calibrate Camera.bat for this capture mode.')
    else:
        warnings.append(f'JPEG cycle p90 {cycle:.2f} s at calibration exposure.')
        if gap and gap < cycle:
            warnings.append('Interval below measured cycle. Frames may slip or skip.')
    if not STUDIO['dmx']['enabled'] and (inside or name=='strobe_echo'):
        warnings.append('Camera only. Light programs are previews. A long exposure records ambient light.')
    if live and v.get('motion.method')=='difference':
        warnings.append('Keep room lights on for difference detection.')
    if name=='motion_bend':
        prog = build_program(v['light.program'],{k[6:]:x for k,x in v.items() if k.startswith('light.')})
    elif name=='strobe_echo' and v['echo.source']=='software':
        n = v['echo.echoes']
        spacing = duration/n if n else 1000/v['echo.hz']
        if spacing<v['echo.pulse_ms']+30:
            warnings.append('Pulses too close. Reduce the count or lengthen the exposure.')
        prog = SoftStrobe(v['echo.level'],v['echo.hz'],v['echo.pulse_ms']/1000,n,v['echo.base_level'])
    else:
        prog = Steady(v.get('light.level',v.get('echo.level',v.get('light.downbeat_level',v.get('light.level_cycle',[1])[0]))))
    if v.get('light.mode')=='hold':
        duration = v['take.frames']*gap*1000+latency+exp+jitter+100
    samples = [prog.state_at((i+.5)*duration/400000,duration/1000).level for i in range(400)]
    return dict(calibrated=bool(cycle),latency=latency,jitter=jitter,margin=margin,inside=inside,exp=exp,
                duration=duration,samples=samples,warnings=warnings,live=live,gap=None if live else gap)

