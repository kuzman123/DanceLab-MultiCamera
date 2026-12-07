"""04 FREEZE POSE - the dancer moves, then FREEZES, and the freeze is captured.

The inverse of Big Move: the camera waits for a real movement, then for stillness,
and shoots the held pose - razor sharp, clean edges for keying. The dancer directs
the camera: every freeze becomes a frame. Optional glow tells the dancer the camera
has seen the move and is waiting for the freeze.

    python 04_freeze_pose.py                (uses configs/freeze_pose.toml)
    python 04_freeze_pose.py --mock
"""
from dancelab.session import Session
from dancelab.programs import Steady
from dancelab.triggers import FreezeTrigger
from dancelab.util import log


def loop(s):
    T, L = s.cfg.section("trigger"), s.cfg.section("light")
    sync = L.opt("sync", "window")
    prog = Steady(float(L.opt("level", 1.0)), L.opt("segments", "ABCD"))
    idle = float(L.opt("idle_level", 0.0))
    ready_glow = float(L.opt("ready_glow", 0.0))   # after a move was seen: "freeze now"

    def on_state(state):
        s.engine.set_idle(ready_glow if (state == "moved" and ready_glow > 0) else idle)

    s.start_motion()
    s.smoke_start()
    trig = FreezeTrigger(s, T, on_state)
    log.info(f"Freeze Pose: move > {trig.move_th:g}% for {trig.min_move:g}s, then still < {trig.still_th:g}% "
             f"for {trig.hold:g}s (require_move={trig.require_move})")

    while not s.should_stop():
        r = trig.wait()
        s.engine.set_idle(idle)
        if r is None:
            break
        score, cov = r
        s.detector.pause()
        s.shoot(prog, sync, "freeze", f"still {score:.1f}% body {cov:.1f}%", "steady")
        s.detector.resume()
        trig.cooldown()
        s.smoke_tick()


if __name__ == "__main__":
    Session("freeze_pose", "freeze_pose.toml", __doc__, needs_liveview=True).run(loop)
