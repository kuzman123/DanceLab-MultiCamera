"""Reusable triggers: fixed interval, BIG move (motion threshold), freeze (stillness after a move)."""
import sys
import time

from .util import now, sleep_until


def meter(score, coverage, threshold=None, label=""):
    """One-line live meter on the console (not written to the log file)."""
    width = 30
    n = int(min(100.0, score) / 100.0 * width * 2)  # 0..50% fills the bar
    n = min(width, n)
    bar = "#" * n + "." * (width - n)
    if threshold is not None:
        ti = min(width - 1, int(threshold / 50.0 * width))
        bar = bar[:ti] + "|" + bar[ti + 1:]
    sys.stdout.write(f"\r  motion {score:5.1f}% [{bar}] body {coverage:4.1f}% {label:<14}")
    sys.stdout.flush()


def clear_meter():
    sys.stdout.write("\r" + " " * 78 + "\r")
    sys.stdout.flush()


class IntervalTrigger:
    def __init__(self, interval_s, start_delay_s=3.0):
        self.interval = float(interval_s)
        self.t_next = now() + float(start_delay_s)

    def wait(self, session):
        sleep_until(self.t_next)
        fired_at = self.t_next
        self.t_next += self.interval
        if self.t_next < now():  # fell behind (smoke, slow camera) -> resync
            self.t_next = now() + self.interval
        return fired_at


class MoveTrigger:
    """Fires when the motion score is ABOVE threshold (and below max_threshold, if set)
    for confirm_updates consecutive live view updates."""

    def __init__(self, session, cfg):
        g = cfg.opt
        self.s = session
        self.det = session.detector
        self.threshold = float(g("threshold", 20.0))
        self.max_threshold = float(g("max_threshold", 0))
        self.confirm = max(1, int(g("confirm_updates", 2)))
        self.cooldown_s = float(g("cooldown_s", 1.5))
        self.show_meter = bool(g("show_meter", True))
        self.arm_delay = float(g("arm_delay_s", 3.0))
        self._armed_at = now() + self.arm_delay

    def wait(self):
        """Block until a big move. Returns (score, coverage) or None if asked to stop."""
        hits = 0
        while not self.s.should_stop():
            if self.s.smoke_tick():  # timed smoke burst while waiting (detection paused inside)
                hits = 0
            r = self.det.next(1.0)
            if r is None:
                self.s.ensure_liveview()
                continue
            score, cov = r
            if self.show_meter:
                meter(score, cov, self.threshold, "arming..." if now() < self._armed_at else "")
            if now() < self._armed_at:
                continue
            ok = score >= self.threshold and (self.max_threshold <= 0 or score <= self.max_threshold)
            hits = hits + 1 if ok else 0
            if hits >= self.confirm:
                if self.show_meter:
                    clear_meter()
                return score, cov
        if self.show_meter:
            clear_meter()
        return None

    def cooldown(self, seconds=None):
        self.det.pause()
        time.sleep(self.cooldown_s if seconds is None else seconds)
        self.det.resume()


class FreezeTrigger:
    """Fires when the dancer FREEZES after moving:
    score >= move_threshold for at least min_move_s, then <= still_threshold for hold_s."""

    def __init__(self, session, cfg, on_state=None):
        g = cfg.opt
        self.s = session
        self.det = session.detector
        self.move_th = float(g("move_threshold", 20.0))
        self.still_th = float(g("still_threshold", 4.0))
        self.min_move = float(g("min_move_s", 0.3))
        self.hold = float(g("hold_s", 0.35))
        self.require_move = bool(g("require_move", True))
        self.cooldown_s = float(g("cooldown_s", 1.0))
        self.show_meter = bool(g("show_meter", True))
        self.arm_delay = float(g("arm_delay_s", 3.0))
        self.on_state = on_state or (lambda state: None)
        self._armed_at = now() + self.arm_delay

    def wait(self):
        state = "wait_move" if self.require_move else "moved"
        self.on_state(state)
        move_t0 = last_high = still_t0 = None
        while not self.s.should_stop():
            if self.s.smoke_tick():  # timed smoke burst: start over, waiting for a move
                state = "wait_move" if self.require_move else "moved"
                self.on_state(state)
                move_t0 = last_high = still_t0 = None
            r = self.det.next(1.0)
            if r is None:
                self.s.ensure_liveview()
                continue
            score, cov = r
            t = now()
            if self.show_meter:
                meter(score, cov, self.still_th if state == "moved" else self.move_th,
                      "arming..." if t < self._armed_at else ("FREEZE NOW" if state == "moved" else "move!"))
            if t < self._armed_at:
                continue
            if state == "wait_move":
                if score >= self.move_th:
                    move_t0 = move_t0 or t
                    last_high = t
                    if t - move_t0 >= self.min_move:
                        state = "moved"
                        self.on_state(state)
                        still_t0 = None
                elif move_t0 and t - last_high > 0.4:
                    move_t0 = None  # the move fizzled out
            else:  # moved: waiting for stillness
                if score <= self.still_th:
                    still_t0 = still_t0 or t
                    if t - still_t0 >= self.hold:
                        if self.show_meter:
                            clear_meter()
                        return score, cov
                else:
                    still_t0 = None
        if self.show_meter:
            clear_meter()
        return None

    def cooldown(self):
        self.det.pause()
        time.sleep(self.cooldown_s)
        self.det.resume()


class Trigger:
    """mode = "interval" or "motion" (big move), chosen in the script's [trigger] section."""

    def __init__(self, session, cfg):
        self.s = session
        self.mode = str(cfg.opt("mode", "interval")).lower()
        if self.mode == "motion":
            session.start_motion()
            self.t = MoveTrigger(session, cfg)
        elif self.mode == "interval":
            self.t = IntervalTrigger(cfg.opt("interval_s", 3.0), cfg.opt("start_delay_s", 3.0))
        else:
            raise ValueError(f"trigger.mode must be 'interval' or 'motion', not '{self.mode}'")

    def wait(self):
        """Returns (trigger_name, detail) or None when the run should stop."""
        if self.mode == "interval":
            self.t.wait(self.s)
            return None if self.s.should_stop() else ("interval", "")
        r = self.t.wait()
        if r is None:
            return None
        self.s.detector.pause()
        return "big_move", f"score {r[0]:.1f}%"

    def done(self):
        if self.mode == "motion":
            self.s.detector.resume()
            self.t.cooldown()
