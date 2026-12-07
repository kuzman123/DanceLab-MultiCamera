"""Small shared helpers: clock, parsing, logging, CSV."""
import csv
import datetime
import logging
import math
import os
import re
import sys
import threading
import time

log = logging.getLogger("dancelab")


# ---------------------------------------------------------------- clock

def now():
    """Monotonic high-resolution clock used for ALL timing (seconds)."""
    return time.perf_counter()


def sleep_until(t):
    """Sleep until perf_counter() >= t. Precise to ~1 ms, stays Ctrl+C friendly."""
    cancel = getattr(threading.current_thread(), "dance_cancel", None)
    while True:
        d = t - now()
        if d <= 0:
            if cancel is not None and cancel.is_set():
                raise KeyboardInterrupt
            return
        if d > 0.003:
            delay = min(d - 0.002, 0.2)
            if cancel is None:
                time.sleep(delay)
            elif cancel.wait(delay):
                raise KeyboardInterrupt
        # last ~2 ms: busy-wait for precision


# ---------------------------------------------------------------- parsing camera values

def parse_shutter(s):
    """'1/250' -> 0.004, '0.5' / '1s' / '1"' / '30' -> seconds. None if not parseable."""
    if s is None:
        return None
    s = str(s).strip().strip('"').strip()
    s = re.sub(r'\s*(sec|s|")$', "", s, flags=re.I)
    m = re.match(r"^1/([0-9]+(?:\.[0-9]+)?)$", s)
    if m:
        d = float(m.group(1))
        return 1.0 / d if d > 0 else None
    try:
        v = float(s)
        return v if v > 0 else None
    except ValueError:
        return None


def parse_iso(s):
    s = re.sub(r"^iso\s*", "", str(s).strip(), flags=re.I)
    try:
        v = float(s)
        return v if v > 0 else None
    except ValueError:
        return None


def parse_aperture(s):
    s = re.sub(r"^f\s*/?\s*", "", str(s).strip(), flags=re.I)
    try:
        v = float(s)
        return v if v > 0 else None
    except ValueError:
        return None


def split_values(raw):
    """Split a DigiCamControl 'list' response into values."""
    raw = (raw or "").replace("\r", "")
    vals = [l.strip() for l in raw.split("\n") if l.strip()]
    if len(vals) == 1:
        one = vals[0].replace(",", " ").replace(";", " ")
        vals = [v for v in one.split(" ") if v]
    return vals


def nearest_value(values, target, parser):
    """Pick the camera string whose numeric value is closest (log scale) to target."""
    best, best_d = None, 1e9
    for v in values:
        n = parser(v)
        if n is None:
            continue
        d = abs(math.log2(n) - math.log2(target))
        if d < best_d:
            best, best_d = v, d
    return best, best_d


def fmt_shutter(sec):
    if sec >= 0.3:
        return f"{sec:g}s"
    return f"1/{round(1 / sec)}"


# ---------------------------------------------------------------- logging / CSV

def setup_logging(log_dir, name, verbose=False):
    os.makedirs(log_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(log_dir, f"{name}_{stamp}")
    root = logging.getLogger("dancelab")
    root.handlers.clear()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    class Fmt(logging.Formatter):
        def format(self, rec):
            s = super().format(rec)
            if rec.levelno >= logging.WARNING:
                s = s.replace("] ", f"] {rec.levelname}: ", 1)
            return s

    fmt = Fmt("[%(asctime)s] %(message)s", "%H:%M:%S")
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.addHandler(sh)
    fh = logging.FileHandler(base + ".log", encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return base


class CsvLog:
    def __init__(self, path, fields):
        self.fields = fields
        self.f = open(path, "w", newline="", encoding="utf-8")
        self.w = csv.DictWriter(self.f, fieldnames=fields, extrasaction="ignore")
        self.w.writeheader()
        self.f.flush()

    def row(self, **kw):
        kw.setdefault("wallclock", datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3])
        self.w.writerow(kw)
        self.f.flush()

    def close(self):
        try:
            self.f.close()
        except Exception:
            pass
