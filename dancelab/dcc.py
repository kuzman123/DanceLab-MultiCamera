"""DigiCamControl web interface client (Settings -> Webserver must be enabled).

Uses only the documented endpoints:
  /?slc=<cmd>&param1=..&param2=..   Single Command System
  /?CMD=<window command>            window commands (LiveViewWnd_Show ...)
  /liveview.jpg                      current live view frame
  /thumb/large/<name>                thumbnail of a captured image
"""
import os
import threading
import urllib.error
import urllib.parse
import urllib.request

from .util import log, now, split_values, nearest_value, parse_shutter, parse_iso, parse_aperture

PARSERS = {"shutterspeed": parse_shutter, "iso": parse_iso, "aperture": parse_aperture}


class DCCError(Exception):
    pass


class DCC:
    def __init__(self, url="http://127.0.0.1:5513", timeout=5.0):
        self.url = url.rstrip("/")
        self.timeout = timeout

    # ------------------------------------------------ raw HTTP
    def _http(self, path, binary=False, timeout=None):
        try:
            with urllib.request.urlopen(self.url + path, timeout=timeout or self.timeout) as r:
                data = r.read()
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            # ConnectionResetError etc. are not URLError: catch so callers see one error type
            raise DCCError(
                f"Cannot reach DigiCamControl at {self.url} ({e}). Is it running, with "
                f"Settings -> Webserver enabled?") from None
        return data if binary else data.decode("utf-8", "replace").strip()

    def slc(self, cmd, p1="", p2="", timeout=None):
        # quote_via=quote: spaces -> %20 (DCC takes '+' literally, e.g. "[Counter 4 digit]")
        q = urllib.parse.urlencode({"slc": cmd, "param1": p1, "param2": p2}, quote_via=urllib.parse.quote)
        return self._http("/?" + q, timeout=timeout)

    def window_cmd(self, name):
        return self._http("/?" + urllib.parse.urlencode({"CMD": name}, quote_via=urllib.parse.quote))

    # ------------------------------------------------ commands
    def ping(self):
        return self.slc("get", "session")

    def set(self, param, value):
        r = self.slc("set", param, value)
        if r and r.strip().upper() != "OK":
            log.warning(f"set {param} {value} -> '{r}'")
            return False
        return True

    def get(self, param):
        return self.slc("get", param)

    def list(self, param):
        return split_values(self.slc("list", param))

    def do(self, command):
        return self.slc("do", command)

    def next_series(self):
        return self.do("NextSeries")

    def last_captured(self):
        try:
            return self.get("lastcaptured")
        except DCCError:
            return ""

    def session_folder(self):
        return self.get("session.folder")

    # ------------------------------------------------ exposure
    def set_exposure(self, shutter="", iso="", aperture=""):
        """Set exposure, matching the requested values to the camera's own value list."""
        for param, want in (("shutterspeed", shutter), ("iso", iso), ("aperture", aperture)):
            if want in ("", None):
                continue
            parser = PARSERS[param]
            target = parser(want)
            if target is None:
                log.warning(f"Cannot parse {param} '{want}', skipped")
                continue
            values = []
            try:
                values = self.list(param)
            except DCCError:
                pass
            choice, dist = nearest_value(values, target, parser) if values else (str(want), 0)
            if choice is None:
                choice, dist = str(want), 0
            if dist > 0.2:
                log.warning(f"{param}: requested {want}, nearest the camera offers is {choice}")
            self.set(param, choice)
            log.info(f"Camera {param}: {choice}")

    def get_exposure_seconds(self):
        return parse_shutter(self.get("shutterspeed"))

    # ------------------------------------------------ capture
    def capture(self, command="capturenoaf"):
        c = command.lower()
        if c == "liveview_capture":
            return self.do("LiveView_Capture")
        if c in ("capture", "capturenoaf"):
            return self.slc(c, timeout=60)
        raise DCCError(f"Unknown capture_command '{command}' (capture | capturenoaf | liveview_capture)")

    def wait_for_file(self, prev, timeout):
        """Wait until lastcaptured changes from prev. Returns file name or None."""
        end = now() + timeout
        while now() < end:
            cur = self.last_captured()
            if cur not in ("-", "", prev):
                return cur
            threading.Event().wait(0.08)
        return None

    # ------------------------------------------------ live view
    def liveview_start(self):
        self.window_cmd("LiveViewWnd_Show")

    def liveview_stop(self):
        try:
            self.window_cmd("LiveViewWnd_Hide")
        except DCCError:
            pass

    def liveview_frame(self):
        return self._http("/liveview.jpg", binary=True, timeout=3)

    def thumbnail(self, name):
        return self._http("/thumb/large/" + urllib.parse.quote(os.path.basename(name)), binary=True)
