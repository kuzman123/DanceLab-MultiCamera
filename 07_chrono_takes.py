"""07 CHRONO TAKES - short timed bursts, one take per folder, for Muybridge-style composites.

Each take: light countdown (dancer sees 3 blinks) -> N frames at a fixed rhythm ->
lights off. Every take goes into its own folder (Take001, Take002 ...), ready to be
keyed and laid out side by side, onion-skinned, or stacked into a 'clone trail'.

    python 07_chrono_takes.py               (uses configs/chrono_takes.toml)
    python 07_chrono_takes.py --mock
"""
import os

from dancelab.session import Session
from dancelab.programs import Steady, Blink
from dancelab.util import log, now, sleep_until


def loop(s):
    K, L = s.cfg.section("take"), s.cfg.section("light")
    frames = int(K.opt("frames", 12))
    gap = float(K.opt("frame_interval_s", 0.4))
    takes = int(K.opt("takes", 0))
    between = str(K.opt("between", "enter")).lower()
    pause = float(K.opt("pause_s", 5.0))
    per_folder = bool(K.opt("folder_per_take", True))
    base_folder = s.dcc.session_folder()
    light_mode = str(L.opt("mode", "hold")).lower()
    level, seg = float(L.opt("level", 1.0)), L.opt("segments", "ABCD")
    idle = float(L.opt("idle_level", 0.0))
    nblink = int(L.opt("countdown_blinks", 3))
    blink_lvl = float(L.opt("countdown_level", 0.25))
    blink_gap = float(L.opt("countdown_interval_s", 0.5))
    s.engine.set_idle(idle)
    take = int(K.opt("first_take", 1))
    log.info(f"Chrono Takes: {frames} frames every {gap:g}s, light {light_mode}, next take: {between}")

    while not s.should_stop() and (takes <= 0 or take < int(K.opt("first_take", 1)) + takes):
        if between == "enter":
            try:
                a = input(f"\n>>> Take {take:03d}: press Enter to start (q + Enter to quit): ")
            except EOFError:
                a = "q"
            if a.strip().lower() == "q":
                break
        tag = f"Take{take:03d}"
        if per_folder:
            s.dcc.set("session.folder", os.path.join(base_folder, tag).replace("\\", "/"))
        s.dcc.set("session.filenametemplate", f"{tag}_[Counter 4 digit]")
        s.dcc.next_series()
        smoke_mode = str(s.cfg.section("smoke").opt("mode", "off")).lower()
        every_take = max(1, int(s.cfg.section("smoke").opt("every", 1)))
        first = int(K.opt("first_take", 1))
        if (smoke_mode == "before_start" and take == first) or \
                (smoke_mode == "every_frames" and (take - first) % every_take == 0):
            s._smoke_burst(s.cfg.section("smoke"))
        elif smoke_mode == "every_seconds":
            s.smoke_tick()

        # countdown: blinks, then GO on the next blink slot
        t_cd = now() + 0.2
        if nblink > 0:
            bl = Blink(nblink, 0.12, blink_gap - 0.12, blink_lvl, seg)
            s.schedule_light(bl, t_cd, bl.duration, prio=5)
        t_go = t_cd + nblink * blink_gap
        log.info(f"{tag}: GO at countdown end")
        if light_mode == "hold":  # light stays on for the whole take
            dur = frames * gap + s.latency + s.exposure_s + s.jitter + 0.1
            s.schedule_light(Steady(level, seg), t_go - 0.05, dur, prio=8)

        for i in range(frames):
            t_send = t_go + i * gap
            if s.camera_busy():
                s.active_job.join(timeout=max(0.05, t_send - now() + gap))
            if t_send < now():
                t_send = now() + 0.005  # camera slower than frame_interval: keep going, log the delay
            sync = "none" if light_mode == "hold" else "window"
            prog = None if light_mode == "hold" else Steady(level, seg)
            s.plan_capture(t_send, prog, sync, tag, f"frame {i + 1}/{frames}", light_mode)
            sleep_until(t_send)
            if s.should_stop():
                break
        s.flush()
        s.engine.clear()
        s.engine.set_idle(idle)
        log.info(f"{tag} done")
        take += 1
        more = takes <= 0 or take < int(K.opt("first_take", 1)) + takes
        if between != "enter" and more and not s.should_stop():
            log.info(f"Next take in {pause:g}s")
            sleep_until(now() + pause)
    if per_folder:
        s.dcc.set("session.folder", base_folder)


if __name__ == "__main__":
    Session("chrono_takes", "chrono_takes.toml", __doc__).run(loop)
