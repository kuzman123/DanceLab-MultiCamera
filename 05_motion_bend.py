"""05 MOTION BEND - slow exposures (0.5 - 1 s+) where the light paints how movement bends.

The shutter stays open for half a second or more; the DMX light program decides
what the movement looks like inside that time:
  rear_burst   ghost trail that resolves into a sharp dancer at the END of the move
  front_burst  sharp dancer at the START, trail dissolving after
  comet_in     faint -> solid: a comet whose head is where the move ends
  comet_out    solid -> faint: the move dissolves
  continuous   even, liquid blur
  sweep        segments A->B->C->D one after another: the light itself moves during the bend
  pulse_trail  soft trail with rhythmic flashes inside (a bridge to Strobe Echo)

    python 05_motion_bend.py                (uses configs/motion_bend.toml)
    python 05_motion_bend.py --mock
"""
from dancelab.session import Session
from dancelab.programs import build_program
from dancelab.triggers import Trigger
from dancelab.util import log, fmt_shutter


def loop(s):
    T, L = s.cfg.section("trigger"), s.cfg.section("light")
    sync = L.opt("sync", "inside")
    cycle = L.opt("program_cycle", []) or [L.opt("program", "rear_burst")]
    progs = [(name, build_program(name, L)) for name in cycle]
    s.engine.set_idle(float(L.opt("idle_level", 0.0)))
    if s.exposure_s < 0.25:
        log.warning(f"Exposure is {fmt_shutter(s.exposure_s)} - Motion Bend wants 0.5 s or longer (camera.shutter)")
    trig = Trigger(s, T)
    s.smoke_start()
    log.info(f"Motion Bend: {fmt_shutter(s.exposure_s)} exposures, programs {cycle}, trigger {trig.mode}")

    while not s.should_stop():
        r = trig.wait()
        if r is None:
            break
        if s.camera_busy():
            log.info("  skipped: camera still busy")
            trig.done()
            continue
        name, prog = progs[(s.frame) % len(progs)]
        s.shoot(prog, sync, r[0], (r[1] + " " + name).strip(), name)
        trig.done()
        s.smoke_tick()


if __name__ == "__main__":
    Session("motion_bend", "motion_bend.toml", __doc__, needs_liveview="auto").run(loop)
