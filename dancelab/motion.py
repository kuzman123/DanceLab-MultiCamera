"""Motion detection on DigiCamControl's live view (http://127.0.0.1:5513/liveview.jpg).

Green-screen method (default): every pixel that is NOT green screen counts as dancer.
The motion score compares the dancer's silhouette now with ~compare_ms ago:

    score_mode "body"  : % of the silhouette that changed   (XOR / UNION x 100)
                         -> independent of how big the dancer is in frame
    score_mode "frame" : % of the whole frame (ROI) that changed

So "how much of the body moved", not "did any pixel flicker". Breathing, hair and
fabric give low scores; arm sweeps, jumps and spins give high ones.

Difference method: plain brightness difference, for shots without green screen.
"""
import io
import threading
import time
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

from .dcc import DCCError
from .util import log, now


class MotionDetector(threading.Thread):
    def __init__(self, dcc, cfg):
        super().__init__(daemon=True, name="motion")
        self.dcc = dcc
        g = cfg.opt
        self.method = str(g("method", "greenscreen")).lower()
        self.width = int(g("analysis_width", 160))
        self.compare_s = float(g("compare_ms", 150)) / 1000.0
        self.score_mode = str(g("score_mode", "body")).lower()
        self.green_min = int(g("green_min", 60))
        self.green_dom = int(g("green_dominance", 25))
        self.smooth = int(g("smooth", 1))
        self.pixel_threshold = int(g("pixel_threshold", 25))
        self.roi = [float(v) for v in g("roi", [0.0, 0.0, 1.0, 1.0])]
        self.min_body = float(g("min_body_percent", 0.5))
        self.max_fps = float(g("max_fps", 25))

        self.score = 0.0
        self.coverage = 0.0
        self.fps = 0.0
        self.last_frame_t = 0.0
        self.last_mask = None
        self.paused = False
        self.running = True
        self._hist = deque()
        self._last_bytes = None
        self._last_data = None
        self._cond = threading.Condition()
        self._seq = 0
        self._errors = 0

    # ------------------------------------------------ API for scripts
    def next(self, timeout=1.0):
        """Block until a new score arrives. Returns (score, coverage) or None on timeout."""
        with self._cond:
            seq = self._seq
            self._cond.wait_for(lambda: self._seq != seq or not self.running, timeout)
            if self._seq == seq:
                return None
            return self.score, self.coverage

    def pause(self):
        self.paused = True

    def resume(self):
        self._hist.clear()
        self.paused = False

    def stop(self):
        self.running = False
        with self._cond:
            self._cond.notify_all()

    def stalled(self, seconds=2.5):
        return self.last_frame_t > 0 and now() - self.last_frame_t > seconds

    # ------------------------------------------------ internals
    def _analyse(self, jpg):
        img = Image.open(io.BytesIO(jpg)).convert("RGB")
        w, h = img.size
        x0, y0, x1, y1 = self.roi
        img = img.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
        cw, ch = img.size
        aw = min(self.width, cw)
        img = img.resize((aw, max(1, int(ch * aw / cw))), Image.BILINEAR)
        a = np.asarray(img, dtype=np.int16)
        if self.method == "difference":
            return a.mean(axis=2)
        r, gch, b = a[..., 0], a[..., 1], a[..., 2]
        green = (gch >= self.green_min) & ((gch - np.maximum(r, b)) >= self.green_dom)
        subj = ~green
        if self.smooth > 0:
            m = Image.fromarray((subj * 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(self.smooth))
            subj = np.asarray(m) > 127
        return subj

    def _score(self, cur, ref):
        if self.method == "difference":
            return float((np.abs(cur - ref) > self.pixel_threshold).mean() * 100.0), 100.0
        coverage = float(cur.mean() * 100.0)
        if coverage < self.min_body:
            return 0.0, coverage
        xor = np.logical_xor(cur, ref).sum()
        if self.score_mode == "frame":
            return float(xor / cur.size * 100.0), coverage
        union = np.logical_or(cur, ref).sum()
        return (float(xor / union * 100.0) if union else 0.0), coverage

    def run(self):
        min_dt = 1.0 / max(1.0, self.max_fps)
        fps_t, fps_n = now(), 0
        while self.running:
            t0 = now()
            if self.paused:
                time.sleep(0.05)
                continue
            try:
                jpg = self.dcc.liveview_frame()
                self._errors = 0
            except (DCCError, OSError) as e:
                self._errors += 1
                if self._errors in (1, 50):
                    log.warning(f"Live view frame not available ({e}). Is live view running?")
                time.sleep(0.2)
                continue
            if not jpg:
                time.sleep(0.02)
                continue
            if jpg == self._last_bytes and self._last_data is not None:
                # identical frame: a perfect freeze (or a stalled live view - see stalled())
                data = self._last_data
                time.sleep(0.03)
            else:
                self._last_bytes = jpg
                try:
                    data = self._analyse(jpg)
                except Exception as e:
                    log.debug(f"live view decode failed: {e}")
                    continue
                self._last_data = data
                self.last_frame_t = now()
            t = now()
            ref = None
            for (th, dh) in self._hist:
                if th <= t - self.compare_s:
                    ref = dh
                else:
                    break
            if ref is None and self._hist:
                ref = self._hist[0][1]
            self._hist.append((t, data))
            while self._hist and self._hist[0][0] < t - (self.compare_s * 3 + 0.5):
                self._hist.popleft()
            if ref is not None and ref.shape == data.shape:
                s, c = self._score(data, ref)
                with self._cond:
                    self.score, self.coverage = s, c
                    if self.method != "difference":
                        self.last_mask = data
                    self._seq += 1
                    self._cond.notify_all()
            fps_n += 1
            if t - fps_t >= 1.0:
                self.fps = fps_n / (t - fps_t)
                fps_t, fps_n = t, 0
            dt = now() - t0
            if dt < min_dt:
                time.sleep(min_dt - dt)
