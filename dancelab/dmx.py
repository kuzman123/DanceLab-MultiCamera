"""DMX output: USB drivers, fixture channel maps, and the real-time light engine.

Preset channel maps (from an earlier blinder manual - may NOT match your fixture):
  A8CH: 1 dimmer, 2 strobe, 3 built-in mode, 4 mode speed, 5-8 white A-D
  D8CH: 1 dimmer, 2-5 white A-D, 6 strobe, 7 built-in mode, 8 mode speed
  L4CH: 1-4 white A-D (no dimmer, no strobe)

mode = "CUSTOM" + a [fixtures.channels] table in studio.toml defines the map directly
(channel numbers relative to the fixture address, 1 = first channel). Find the real map
with tools/dmx_test.py option 9 (channel walk).
"""
import threading
import time
from collections import namedtuple

from .util import log, now

SEG_A, SEG_B, SEG_C, SEG_D = 1, 2, 4, 8
ALL_SEGMENTS = 15

LightState = namedtuple("LightState", "level mask strobe")  # level 0..1, mask bits A-D, strobe 0-255 or None
DARK = LightState(0.0, ALL_SEGMENTS, None)

FIXTURE_MODES = {
    "A8CH": {"dimmer": 1, "strobe": 2, "program": 3, "program_speed": 4, "segments": [5, 6, 7, 8]},
    "D8CH": {"dimmer": 1, "segments": [2, 3, 4, 5], "strobe": 6, "program": 7, "program_speed": 8},
    "L4CH": {"segments": [1, 2, 3, 4]},
}


class DMXError(Exception):
    pass


# ---------------------------------------------------------------- drivers

class DummyDriver:
    """No hardware. Optionally records frames (used by --mock and tests)."""

    def __init__(self, verbose=False):
        self.verbose = verbose
        self.last = None

    def send(self, data):
        if self.verbose and data != self.last:
            log.debug("DMX " + " ".join(str(b) for b in data[:16]))
        self.last = bytes(data)

    def close(self):
        pass


def _open_serial(port, **kw):
    try:
        import serial
    except ImportError:
        raise DMXError("pyserial missing: pip install pyserial") from None
    try:
        return serial.Serial(port, **kw)
    except Exception as e:
        ports = ""
        try:
            from serial.tools import list_ports
            ports = ", ".join(f"{p.device} ({p.description})" for p in list_ports.comports()) or "none found"
        except Exception:
            pass
        raise DMXError(f"Cannot open DMX port {port}: {e}\nAvailable ports: {ports}") from None


class EnttecProDriver:
    """Enttec DMX USB Pro and compatible clones (interface has its own processor)."""

    def __init__(self, port, channels=512):
        self.ser = _open_serial(port, baudrate=57600, timeout=1)
        self.channels = channels

    def send(self, data):
        payload = b"\x00" + bytes(data[: self.channels])
        n = len(payload)
        self.ser.write(bytes([0x7E, 6, n & 0xFF, n >> 8]) + payload + b"\xE7")

    def close(self):
        self.ser.close()


class OpenDmxDriver:
    """FTDI-based 'Open DMX' cables (most cheap USB-DMX cables).
    The PC generates the DMX signal, so the engine must refresh continuously."""

    def __init__(self, port, channels=512):
        self.ser = _open_serial(port, baudrate=250000, bytesize=8, parity="N", stopbits=2, timeout=1)
        self.channels = max(24, min(512, channels))

    def send(self, data):
        self.ser.break_condition = True
        time.sleep(0.0002)
        self.ser.break_condition = False
        self.ser.write(b"\x00" + bytes(data[: self.channels]))

    def close(self):
        self.ser.close()


def make_driver(dmx_cfg, force_dummy=False):
    kind = "dummy" if force_dummy else str(dmx_cfg.opt("driver", "open_dmx")).lower()
    ch = int(dmx_cfg.opt("frame_channels", 512))
    if kind == "dummy":
        return DummyDriver(verbose=bool(dmx_cfg.opt("verbose", False)))
    if kind == "enttec_pro":
        return EnttecProDriver(dmx_cfg.port, ch)
    if kind == "open_dmx":
        return OpenDmxDriver(dmx_cfg.port, ch)
    raise DMXError(f"Unknown dmx.driver '{kind}' (open_dmx | enttec_pro | dummy)")


# ---------------------------------------------------------------- fixtures

def _custom_map(name, ch):
    """Validate a [fixtures.channels] table.

    dimmer/strobe/program/program_speed = int
    segments = [int | [int, ...], ...]   one entry per segment A, B, C, D; an entry may list several
                                         channels that always move together (e.g. warm + cool of one lamp)
    """
    if not ch:
        raise DMXError(f"Fixture '{name}': mode CUSTOM needs a [fixtures.channels] table in studio.toml")
    m = {}
    for k in ("dimmer", "strobe", "program", "program_speed"):
        if ch.get(k):
            m[k] = int(ch[k])
    segs = ch.get("segments") or []
    if isinstance(segs, int):
        segs = [segs]
    m["segments"] = [[int(c) for c in s] if isinstance(s, list) else [int(s)] for s in segs]
    if len(m["segments"]) > 4:
        raise DMXError(f"Fixture '{name}': at most 4 segments (A-D); group channels inside one segment instead")
    if not m["segments"] and "dimmer" not in m:
        raise DMXError(f"Fixture '{name}': channels needs at least 'dimmer' or 'segments'")
    return m


def _rel_table(name, key, t, lo, hi):
    """{"3" = 0.5} style table (relative channel -> number) from studio.toml."""
    out = {}
    for k, v in (t or {}).items():
        c = int(k)
        if c < 1 or not lo <= float(v) <= hi:
            raise DMXError(f"Fixture '{name}': {key} entry {k} = {v} out of range ({lo}..{hi})")
        out[c] = v
    return out


class Fixture:
    def __init__(self, name, mode, address, max_level=1.0, strobe_off_value=0, channels=None,
                 scale=None, fixed=None):
        mode = str(mode).upper()
        if mode == "CUSTOM":
            self.map = _custom_map(name, channels)
        elif mode in FIXTURE_MODES:
            p = FIXTURE_MODES[mode]
            self.map = dict(p, segments=[[c] for c in p["segments"]])
        else:
            raise DMXError(f"Fixture '{name}': unknown mode '{mode}' (CUSTOM | A8CH | D8CH | L4CH)")
        if not 1 <= int(address) <= 512:
            raise DMXError(f"Fixture '{name}': address must be 1..512")
        self.name, self.mode, self.address = name, mode, int(address)
        # scale: per-channel factor 0..1 on segment output (colour mix, e.g. warm 0.6 + cool 1.0)
        # fixed: channels held at a constant value (e.g. a mode channel that must stay 0)
        self.scale = _rel_table(name, "scale", scale, 0.0, 1.0)
        self.fixed = {c: int(v) for c, v in _rel_table(name, "fixed", fixed, 0, 255).items()}
        used = ([c for k, c in self.map.items() if k != "segments"]
                + [c for s in self.map["segments"] for c in s] + list(self.fixed))
        self.footprint = max(used)
        if min(used) < 1 or self.address + self.footprint - 1 > 512:
            raise DMXError(f"Fixture '{name}': address {self.address} + {self.footprint} channels runs past 512 "
                           f"(set the fixture address lower, e.g. 001)")
        self.max_level = float(max_level)
        self.strobe_off = int(strobe_off_value)

    @property
    def has_strobe(self):
        return "strobe" in self.map

    def _ch(self, rel):
        return self.address - 1 + rel - 1  # 0-based universe index

    def render(self, st, uni):
        lvl = max(0.0, min(1.0, st.level)) * self.max_level
        v = int(round(lvl * 255))
        segs = self.map["segments"]
        has_dim = "dimmer" in self.map
        if has_dim:
            uni[self._ch(self.map["dimmer"])] = v
        seg_v = 255 if has_dim else v
        for i, chans in enumerate(segs):
            on = st.mask & (1 << i)
            for c in chans:
                uni[self._ch(c)] = int(round(seg_v * self.scale.get(c, 1.0))) if on else 0
        for c, val in self.fixed.items():
            uni[self._ch(c)] = val
        if "strobe" in self.map:
            uni[self._ch(self.map["strobe"])] = int(st.strobe) if st.strobe is not None else self.strobe_off
        for k in ("program", "program_speed"):
            if k in self.map:
                uni[self._ch(self.map[k])] = 0  # built-in programs always off


def make_fixtures(studio):
    out = []
    for f in studio.opt("fixtures", []) or []:
        out.append(Fixture(f.opt("name", f"fixture{len(out) + 1}"), f.mode, f.address,
                           f.opt("max_level", 1.0), f.opt("strobe_off_value", 0), f.opt("channels"),
                           f.opt("scale"), f.opt("fixed")))
    if not out:
        raise DMXError("No [[fixtures]] defined in studio.toml")
    return out


# ---------------------------------------------------------------- engine

class Cue:
    __slots__ = ("start", "end", "program", "targets", "prio", "seq")

    def __init__(self, start, end, program, targets, prio, seq):
        self.start, self.end, self.program = start, end, program
        self.targets, self.prio, self.seq = targets, prio, seq


class LightEngine:
    """Renders scheduled light programs to DMX in a background thread.

    Times are perf_counter() seconds. Later-scheduled cues win over earlier ones
    while they overlap (priority first, then scheduling order)."""

    def __init__(self, driver, fixtures, refresh_hz=40, smoke_cfg=None):
        self.driver = driver
        self.fixtures = fixtures
        self.period = 1.0 / max(5.0, float(refresh_hz))
        self.idle = {f.name: DARK for f in fixtures}
        self.cues = []
        self.smoke_cues = []
        self.seq = 0
        self.lock = threading.Lock()
        self.smoke = smoke_cfg
        self.running = False
        self.send_errors = 0
        self.blackout = None  # Optional latched event owned by the console
        self.thread = threading.Thread(target=self._loop, daemon=True, name="dmx")

    # ------------------------------------------------ public API
    def start(self):
        self.running = True
        self.thread.start()

    def schedule(self, program, start, duration, targets=None, prio=0):
        with self.lock:
            self.seq += 1
            self.cues.append(Cue(start, start + max(0.0, duration), program, targets, prio, self.seq))

    def set_idle(self, level, mask=ALL_SEGMENTS, targets=None):
        with self.lock:
            for f in self.fixtures:
                if targets is None or f.name in targets:
                    self.idle[f.name] = LightState(level, mask, None)

    def clear(self):
        with self.lock:
            self.cues.clear()

    def smoke_burst(self, start, duration):
        if not self.smoke or not self.smoke.opt("enabled", False):
            log.info("(smoke burst requested but [smoke] is disabled in studio.toml)")
            return False
        with self.lock:
            self.smoke_cues.append((start, start + duration))
        return True

    def light_amount(self, t=None):
        """Approximate light output 0..1 right now (used by the mock camera)."""
        states = self._compute(now() if t is None else t)
        best = 0.0
        for st in states.values():
            segs = bin(st.mask & 15).count("1") / 4.0
            amt = st.level * segs
            if st.strobe is not None and st.strobe > 0:
                amt *= 0.3  # fixture strobe: rough duty cycle
            best = max(best, amt)
        return best

    def stop(self):
        self.running = False
        if self.thread.is_alive():
            self.thread.join(timeout=1)
        zero = bytearray(512)
        for _ in range(3):
            try:
                self.driver.send(zero)
            except Exception:
                pass
            time.sleep(0.03)
        try:
            self.driver.close()
        except Exception:
            pass

    # ------------------------------------------------ internals
    def _compute(self, t):
        with self.lock:
            active = [c for c in self.cues if c.start <= t < c.end]
            idle = dict(self.idle)
        active.sort(key=lambda c: (c.prio, c.seq))
        states = {}
        for f in self.fixtures:
            st = idle[f.name]
            for c in active:
                if c.targets is None or f.name in c.targets:
                    s = c.program.state_at(t - c.start, c.end - c.start)
                    if s is not None:
                        st = s
            states[f.name] = st
        return states

    def _loop(self):
        nxt = now()
        while self.running:
            t = now()
            with self.lock:
                self.cues = [c for c in self.cues if c.end > t]
                self.smoke_cues = [s for s in self.smoke_cues if s[1] > t]
                smoke_on = any(a <= t < b for a, b in self.smoke_cues)
            uni = bytearray(512)
            states = self._compute(t)
            for f in self.fixtures:
                f.render(states[f.name], uni)
            if self.smoke and self.smoke.opt("enabled", False) and int(self.smoke.opt("channel", 0)) > 0:
                ch = int(self.smoke.channel) - 1
                uni[ch] = int(self.smoke.opt("on_value", 255) if smoke_on else self.smoke.opt("off_value", 0))
            try:
                if self.blackout is not None and self.blackout.is_set():
                    uni = bytearray(512)
                self.driver.send(uni)
                self.send_errors = 0
            except Exception as e:
                self.send_errors += 1
                if self.send_errors in (1, 100):
                    log.error(f"DMX send failed: {e}")
            nxt += self.period
            d = nxt - now()
            if d > 0:
                time.sleep(d)
            else:
                nxt = now()
