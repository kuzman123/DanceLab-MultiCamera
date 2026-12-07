"""03 BIG MOVE - motion-threshold trigger: small movements are ignored, big ones fire.

Watches the live view, measures how much of the dancer's silhouette changes, and
shoots (light synced) only when the change crosses your threshold. Optional burst
catches the peak of a jump; optional max threshold skips mid-spin blur.

    python 03_big_move.py                   (uses configs/big_move.toml)
    python 03_big_move.py --mock
Tune the threshold first with:  python tools/motion_meter.py --config configs/big_move.toml
"""
from dancelab.session import Session
from dancelab.programs import Steady
from dancelab.triggers import MoveTrigger
from dancelab.util import log, now, sleep_until


def loop(s):
    T, L = s.cfg.section("trigger"), s.cfg.section("light")
    sync = L.opt("sync", "window")
    prog = Steady(float(L.opt("level", 1.0)), L.opt("segments", "ABCD"))
    idle = float(L.opt("idle_level", 0.0))
    glow = float(L.opt("armed_glow", 0.0))
    burst = max(1, int(T.opt("burst_frames", 1)))
    burst_gap = float(T.opt("burst_interval_s", 0.35))

    s.start_motion()
    s.smoke_start()
    trig = MoveTrigger(s, T)
    log.info(f"Big Move: threshold {trig.threshold:g}% ({s.cfg.section('motion').opt('score_mode', 'body')}), "
             f"max {trig.max_threshold:g} (0=off), confirm {trig.confirm}, burst {burst}, cooldown {trig.cooldown_s:g}s")

    while not s.should_stop():
        s.engine.set_idle(glow if glow > 0 else idle)
        r = trig.wait()
        s.engine.set_idle(idle)
        if r is None:
            break
        score, cov = r
        s.detector.pause()
        for b in range(burst):
            t_b = now()
            s.shoot(prog, sync, "big_move", f"score {score:.1f}% body {cov:.1f}%"
                          + (f" burst {b + 1}/{burst}" if burst > 1 else ""), "steady")
            if s.should_stop():
                break
            if b < burst - 1:
                sleep_until(t_b + burst_gap)
        s.detector.resume()
        trig.cooldown()
        s.smoke_tick()


if __name__ == "__main__":
    Session("big_move", "big_move.toml", __doc__, needs_liveview=True).run(loop)
