"""01 PIXILATION - fixed interval, sharp frames, light synced to every exposure.

The classic: the dancer becomes a stop-motion puppet. Optional pose cue tells the
dancer *when* the next frame happens, so they can hold poses pose-to-pose.

    python 01_pixilation.py                 (uses configs/pixilation.toml)
    python 01_pixilation.py --mock          (rehearsal, no hardware)
"""
from dancelab.session import Session
from dancelab.programs import Steady, Blink
from dancelab.triggers import IntervalTrigger
from dancelab.util import log, now


def loop(s):
    L, T, C = s.cfg.section("light"), s.cfg.section("timing"), s.cfg.section("cue")
    levels = L.opt("level_cycle", [1.0]) or [1.0]
    segs = L.opt("segment_cycle", ["ABCD"]) or ["ABCD"]
    sync = L.opt("sync", "window")
    s.engine.set_idle(float(L.opt("idle_level", 0.0)))
    s.smoke_start()

    cue_on = bool(C.opt("enabled", False))
    cue_lead = float(C.opt("lead_s", 0.6))
    cue_prog = Steady(float(C.opt("level", 0.12)), C.opt("segments", "ABCD"))
    cue_dur = float(C.opt("duration_ms", 120)) / 1000.0

    log.info(f"Pixilation: every {T.interval_s}s, light {sync}, levels {levels}, segments {segs}")
    trig = IntervalTrigger(T.interval_s, T.opt("start_delay_s", 3.0))
    if cue_on:
        s.schedule_light(Blink(3, 0.12, 0.38, float(C.opt("level", 0.12))), now() + 0.2, 1.5)

    while not s.should_stop():
        if cue_on:  # pose cue: a soft blink shortly before each frame
            s.schedule_light(cue_prog, trig.t_next - cue_lead, cue_dur, prio=5)
        trig.wait(s)
        if s.camera_busy():
            log.info("  skipped: camera still busy (interval too short for this camera/transfer)")
            continue
        i = s.frame
        lvl, seg = float(levels[i % len(levels)]), segs[i % len(segs)]
        s.plan_capture(now() + 0.005, Steady(lvl, seg), sync, "interval", f"level {lvl:.2f} seg {seg}", "steady")
        s.smoke_tick()


if __name__ == "__main__":
    Session("pixilation", "pixilation.toml", __doc__).run(loop)
