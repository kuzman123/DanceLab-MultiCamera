"""02 BEAT LOCK - frames and light hits locked to the music's BPM.

Plays your track (WAV) and fires the camera so every frame lands ON a beat, with the
blinder hitting that beat inside the frame. Optional light pulses on every beat give
the dancer a visual metronome.

    python 02_beat_lock.py                  (uses configs/beat_lock.toml)
    python 02_beat_lock.py --mock
"""
import os
import sys
import threading
import wave

from dancelab.session import Session, resolve_path
from dancelab.programs import Steady
from dancelab.util import log, now, sleep_until


def wav_duration(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def play_wav(path):
    """Start async playback. Returns True if playing."""
    if sys.platform != "win32":
        log.warning("Audio playback uses Windows 'winsound' - running a silent clock instead")
        return False
    import winsound
    winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    return True


def stop_wav():
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(None, 0)


def loop(s):
    M, Cp, L = s.cfg.section("music"), s.cfg.section("capture"), s.cfg.section("light")
    bpm = float(M.bpm)
    period = 60.0 / bpm
    bpb = int(M.opt("beats_per_bar", 4))
    every = max(1, int(Cp.opt("every_beats", 2)))
    offset = int(Cp.opt("offset_beats", 0))
    sync = Cp.opt("sync", "window")
    down_lvl, beat_lvl = float(L.opt("downbeat_level", 1.0)), float(L.opt("beat_level", 0.5))
    pulse_all = bool(L.opt("pulse_all_beats", True))
    pulse_s = float(L.opt("pulse_ms", 80)) / 1000.0
    segs = L.opt("segments_by_beat", ["ABCD"]) or ["ABCD"]
    capture_lvl = L.opt("capture_level", 0)  # 0 = use downbeat/beat level
    s.engine.set_idle(float(L.opt("idle_level", 0.0)))

    exp = s.exposure_s
    margin = s.jitter + s.window_extra
    lead = s.latency + exp / 2.0  # send capture this long before the beat
    if every * period < exp + 0.5:
        log.warning(f"Capturing every {every} beat(s) = {every * period:.2f}s - very tight for most cameras")

    start_k = (int(M.opt("start_bar", 1)) - 1) * bpb
    end_bar = int(M.opt("end_bar", 0))
    end_k = end_bar * bpb if end_bar > 0 else None

    audio = resolve_path(M.opt("audio_file", ""))
    s.smoke_start()
    if audio:
        if not os.path.exists(audio):
            log.error(f"audio_file not found: {audio}")
            return
        dur = wav_duration(audio)
        last_k = int((dur - float(M.opt("first_beat_s", 0.0))) / period) - 1
        end_k = min(end_k, last_k + 1) if end_k else last_k + 1
        log.info(f"Track {os.path.basename(audio)}: {dur:.1f}s, {bpm:g} BPM, beats {start_k}..{end_k - 1}")
        # Start playback slightly in the future so even a beat at 0.0 s can be captured
        t_call = now() + lead + 0.6
        threading.Thread(target=lambda: (sleep_until(t_call), play_wav(audio)), daemon=True).start()
        t0 = t_call + float(M.opt("audio_latency_ms", 0)) / 1000.0
        t_first = t0 + float(M.opt("first_beat_s", 0.0))
    else:
        bars = int(M.opt("count_in_bars", 1))
        t_first = now() + 1.0 + bars * bpb * period
        log.info(f"No audio file: count-in {bars} bar(s) - start your music on the beat after the blinks")
        for k in range(bars * bpb):
            tb = t_first - (bars * bpb - k) * period
            s.schedule_light(Steady(0.6 if k % bpb == 0 else 0.25), tb, pulse_s, prio=5)
        start_k = 0

    def beat_time(k):
        return t_first + k * period

    def captured(k):
        return k >= start_k and (k - start_k - offset) % every == 0

    def overlaps_capture(k, t_a, t_b):
        for j in range(k - 3, k + 4):
            if j != k and captured(j):
                tb = beat_time(j)
                if t_a < tb + exp / 2 + margin and t_b > tb - exp / 2 - margin:
                    return True
        return False

    k = start_k if audio else 0
    while not s.should_stop() and (end_k is None or k < end_k):
        tb = beat_time(k)
        bar, beat_in_bar = k // bpb + 1, k % bpb + 1
        level = down_lvl if beat_in_bar == 1 else beat_lvl
        seg = segs[(beat_in_bar - 1) % len(segs)]
        if captured(k):
            t_send = tb - lead
            sleep_until(min(t_send, tb) - 0.3)
            if t_send < now() + 0.005:
                log.info(f"  bar {bar} beat {beat_in_bar}: too late to fire, skipped")
            else:
                if s.camera_busy():
                    s.active_job.join(timeout=max(0.0, t_send - now() - 0.02))
                if s.camera_busy():
                    log.info(f"  bar {bar} beat {beat_in_bar}: camera busy, skipped")
                else:
                    lvl = float(capture_lvl) if capture_lvl else level
                    detail = f"bar {bar} beat {beat_in_bar}"
                    if sync == "inside":
                        s.plan_capture(t_send, None, "inside", "beat", detail, "pulse")
                        s.schedule_light(Steady(lvl, seg), tb - pulse_s / 2, pulse_s)
                    else:
                        s.plan_capture(t_send, Steady(lvl, seg), sync, "beat", detail, "window")
        elif pulse_all:
            sleep_until(tb - 0.3)
            a, b = tb - pulse_s / 2, tb + pulse_s / 2
            if not overlaps_capture(k, a, b):
                s.schedule_light(Steady(level, seg), a, pulse_s, prio=5)
        k += 1
    sleep_until(beat_time(k) + 0.5)
    stop_wav()


if __name__ == "__main__":
    Session("beat_lock", "beat_lock.toml", __doc__).run(loop)
