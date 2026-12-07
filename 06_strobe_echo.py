"""06 STROBE ECHO - several frozen copies of the dancer in ONE frame (Edgerton / Marey).

A slow exposure (0.5 - 2 s) in a dark studio, with the blinder flashing N times inside
it. Each flash freezes the dancer once -> a chronophotograph in a single image.
On green screen the copies key as translucent ghosts.

  source = "software": the PC flashes the light -> exact number + timing of echoes
  source = "fixture" : the blinder's own strobe channel -> shorter flashes (sharper),
                       but free-running (count varies +/- 1). Needs D8CH or A8CH mode.

    python 06_strobe_echo.py                (uses configs/strobe_echo.toml)
    python 06_strobe_echo.py --mock
"""
from dancelab.session import Session
from dancelab.programs import SoftStrobe, FixtureStrobe
from dancelab.triggers import Trigger
from dancelab.util import log, fmt_shutter


def loop(s):
    T, E = s.cfg.section("trigger"), s.cfg.section("echo")
    source = str(E.opt("source", "software")).lower()
    level, seg = float(E.opt("level", 1.0)), E.opt("segments", "ABCD")
    s.engine.set_idle(float(E.opt("idle_level", 0.0)))
    exp = s.exposure_s

    if source == "fixture":
        if not all(f.has_strobe for f in s.fixtures):
            log.error("source = 'fixture' needs a strobe channel in the fixture map (studio.toml: channels.strobe, or D8CH/A8CH)")
            return
        prog = FixtureStrobe(level, int(E.opt("fixture_strobe_value", 180)), seg)
        desc = f"fixture strobe value {E.opt('fixture_strobe_value', 180)}"
    else:
        echoes = int(E.opt("echoes", 6))
        hz = float(E.opt("hz", 8))
        pulse = float(E.opt("pulse_ms", 30)) / 1000.0
        prog = SoftStrobe(level, hz, pulse, echoes, float(E.opt("base_level", 0.0)), seg)
        n = echoes if echoes > 0 else int(hz * exp)
        desc = f"{n} echoes in {fmt_shutter(exp)} ({pulse * 1000:.0f} ms flashes)"
        spacing = exp / max(1, n)
        if spacing < pulse + 0.03:
            log.warning("Echoes too dense for the DMX refresh rate - fewer echoes or longer exposure")

    if exp < 0.3:
        log.warning(f"Exposure {fmt_shutter(exp)} is short for echoes - use 0.5 s to 2 s (camera.shutter)")
    trig = Trigger(s, T)
    s.smoke_start()
    log.info(f"Strobe Echo: {desc}, trigger {trig.mode}")

    while not s.should_stop():
        r = trig.wait()
        if r is None:
            break
        if s.camera_busy():
            log.info("  skipped: camera still busy")
            trig.done()
            continue
        s.shoot(prog, "inside", r[0], (r[1] + " " + desc).strip(), source)
        trig.done()
        s.smoke_tick()


if __name__ == "__main__":
    Session("strobe_echo", "strobe_echo.toml", __doc__, needs_liveview="auto").run(loop)
