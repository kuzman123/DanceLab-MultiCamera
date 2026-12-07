"""Mock DigiCamControl: a fake camera + web server for rehearsals and testing without hardware.

- Answers the same web API as DigiCamControl.
- Serves a synthetic live view: a dark 'dancer' on green screen doing an 8 s loop of
  small moves (0-3 s), one BIG move (3-4 s), a frozen pose (4-5 s), small moves (5-8 s).
- Captures have realistic latency + jitter, and the saved image brightness reflects how
  much DMX light the (dummy) fixture gave during the exposure - so latency calibration
  and light sync can be verified end to end.
"""
import io
import math
import os
import random
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw

from .util import now, parse_shutter

SHUTTERS = ("1/8000 1/4000 1/2000 1/1000 1/500 1/250 1/125 1/60 1/30 1/15 1/8 1/4 "
            "0.5 1 2 4 8 15 30").split()
ISOS = "100 200 400 800 1600 3200 6400".split()
APERTURES = "1.8 2.8 4 5.6 8 11 16".split()


class MockDCC:
    def __init__(self, folder, light_probe=None, latency_s=0.15, jitter_s=0.025, transfer_s=0.25):
        os.makedirs(folder, exist_ok=True)
        self.settings = {"shutterspeed": "1/250", "iso": "100", "aperture": "8", "mode": "M",
                         "session.folder": folder, "session.filenametemplate": "DSC_[Counter 4 digit]",
                         "session": "Default"}
        self.lists = {"shutterspeed": SHUTTERS, "iso": ISOS, "aperture": APERTURES}
        self.light_probe = light_probe
        self.latency, self.jitter, self.transfer = latency_s, jitter_s, transfer_s
        self.counter = 0
        self.series = 1
        self.last = ""
        self.busy = False
        self.lv_on = False
        self.t0 = now()
        self.lock = threading.Lock()
        self.captures = []  # (t_open, exposure, brightness, name)
        self.traces = []    # (name, exposure, [(t_in_exposure, light), ...]) - light inside each exposure
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                code, body, ctype = mock.handle(self.path)
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        if os.environ.get("DANCELAB_TRACE"):
            import json
            with open(os.environ["DANCELAB_TRACE"], "w") as f:
                json.dump(self.traces, f)

    # ------------------------------------------------ request routing
    def handle(self, path):
        u = urllib.parse.urlparse(path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
        txt = "text/plain"
        if u.path == "/liveview.jpg":
            if not self.lv_on:
                return 404, b"", txt
            return 200, self.render_liveview(), "image/jpeg"
        if u.path.startswith("/thumb/large/"):
            p = os.path.join(self.settings["session.folder"], urllib.parse.unquote(u.path.split("/")[-1]))
            if os.path.exists(p):
                return 200, open(p, "rb").read(), "image/jpeg"
            return 404, b"", txt
        if "CMD" in q:
            return 200, self.window_cmd(q["CMD"]).encode(), txt
        if "slc" in q:
            return 200, self.slc(q["slc"].lower(), q.get("param1", ""), q.get("param2", "")).encode(), txt
        return 404, b"", txt

    def window_cmd(self, c):
        if c == "LiveViewWnd_Show":
            self.lv_on = True
        elif c == "LiveViewWnd_Hide":
            self.lv_on = False
        elif c in ("Capture", "LiveView_Capture"):
            return self.capture()
        elif c == "NextSeries":
            self.series += 1
        return "OK"

    def slc(self, cmd, p1, p2):
        if cmd == "get":
            if p1 == "lastcaptured":
                return "-" if self.busy else self.last
            return self.settings.get(p1, "")
        if cmd == "set":
            self.settings[p1] = p2
            return "OK"
        if cmd == "list":
            return "\n".join(self.lists.get(p1, []))
        if cmd in ("capture", "capturenoaf"):
            return self.capture()
        if cmd == "do":
            return self.window_cmd(p1)
        return f"Unknown command {cmd}"

    # ------------------------------------------------ camera simulation
    def capture(self):
        with self.lock:
            if self.busy:
                return "Camera busy"
            self.busy = True
        threading.Thread(target=self._expose, daemon=True).start()
        return "OK"

    def _expose(self):
        t_cmd = now()
        lat = max(0.02, random.gauss(self.latency, self.jitter))
        exp = parse_shutter(self.settings["shutterspeed"]) or 0.004
        t_open = t_cmd + lat
        while now() < t_open:
            threading.Event().wait(0.001)
        total, n = 0.0, 0
        end = t_open + exp
        trace = []
        while True:
            t = now()
            if self.light_probe:
                v = self.light_probe()
                total += v
                trace.append((t - t_open, v))
            n += 1
            if t >= end:
                break
            threading.Event().wait(0.002)
        light = total / max(1, n)
        bright = max(0, min(255, int(15 + light * 230 + random.gauss(0, 2))))
        threading.Event().wait(self.transfer)
        self.counter += 1
        tpl = self.settings["session.filenametemplate"]
        name = re.sub(r"\[Counter (\d) digit\]", lambda m: str(self.counter).zfill(int(m.group(1))), tpl) + ".jpg"
        folder = self.settings["session.folder"]
        os.makedirs(folder, exist_ok=True)
        Image.new("RGB", (64, 48), (bright, bright, bright)).save(os.path.join(folder, name), quality=90)
        self.captures.append((t_open - self.t0, exp, bright, name))
        self.traces.append((name, exp, trace))
        self.last = name
        self.busy = False

    def scene_state(self, t):
        """Dancer pose for time t (8 s loop)."""
        c = t % 8.0
        cx, arm = 0.5, 20.0
        if c < 3.0 or c >= 5.0:  # small moves: tiny sway + small arm wiggle
            cx += 0.004 * math.sin(2 * math.pi * 0.8 * t)
            arm += 4 * math.sin(2 * math.pi * 1.1 * t)
        elif c < 4.0:  # BIG move: travel + big arm sweep
            u = c - 3.0
            cx += 0.22 * math.sin(math.pi * u)
            arm += 100 * math.sin(math.pi * u)
        else:  # freeze: hold the end pose of the big move
            pass
        return cx, arm

    def render_liveview(self):
        W, H = 320, 240
        img = Image.new("RGB", (W, H), (45, 175, 65))
        d = ImageDraw.Draw(img)
        cx, arm = self.scene_state(now() - self.t0)
        x = cx * W
        body = (85, 70, 60)
        d.ellipse([x - 22, 95, x + 22, 200], fill=body)
        d.ellipse([x - 13, 62, x + 13, 92], fill=body)
        for side in (-1, 1):
            a = math.radians(arm) * side
            x2 = x + side * 18 + math.sin(a) * 55
            y2 = 110 + math.cos(a) * 55
            d.line([x + side * 18, 110, x2, y2], fill=body, width=9)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80)
        return buf.getvalue()
