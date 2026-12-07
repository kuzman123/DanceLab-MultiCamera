"""Shared runner for every DanceLab script: config, camera, DMX, capture+light sync, smoke, logging."""
import argparse
import os
import sys
import threading
import time

from . import profiles
from .config import load_configs, ConfigError
from .dcc import DCC, DCCError
from .dmx import LightEngine, make_driver, make_fixtures, DMXError
from .motion import MotionDetector
from .util import log, now, sleep_until, setup_logging, CsvLog, fmt_shutter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSV_FIELDS = ["frame", "wallclock", "t", "trigger", "detail", "sync", "light", "exposure", "file", "status"]


class CaptureJob(threading.Thread):
    """Sends one capture at an exact time and waits for the file in the background."""

    def __init__(self, sess, prev, t_send, info):
        super().__init__(daemon=True, name="capture")
        self.sess, self.prev, self.t_send, self.info = sess, prev, t_send, info or {}
        self.file, self.status, self.t_sent = None, "pending", None

    def run(self):
        s = self.sess
        self.dance_cancel = s.cancel
        try:
            sleep_until(self.t_send)
        except KeyboardInterrupt:
            self.status = "cancelled"
            return
        self.t_sent = now()
        try:
            r = s.dcc.capture(s.capture_command)
        except DCCError as e:
            self.status = f"error: {e}"
            return
        if r and r.strip().upper() != "OK":
            self.status = f"camera said: {r}"
            log.warning(f"Capture refused: {r}")
            return
        self.file = s.dcc.wait_for_file(self.prev, s.exposure_s + s.transfer_timeout)
        self.status = "ok" if self.file else "no file (timeout)"
        if not self.file:
            log.warning("No new file arrived - camera busy, card full or transfer slow?")
        if s.restart_lv:
            try:
                s.dcc.liveview_start()
            except DCCError:
                pass


class Session:
    def __init__(self, name, default_config, description="", needs_liveview=False):
        self.name = name
        self.cancel = None  # Optional control-panel cancellation event
        ap = argparse.ArgumentParser(description=description)
        ap.add_argument("--config", default=os.path.join(BASE_DIR, "configs", default_config),
                        help="script config (TOML)")
        ap.add_argument("--studio", default=os.path.join(BASE_DIR, "studio.toml"),
                        help="studio hardware config (TOML)")
        ap.add_argument("--mock", action="store_true",
                        help="rehearsal: fake camera + no DMX hardware (no DigiCamControl needed)")
        ap.add_argument("--no-dmx", action="store_true", help="real camera, but don't touch DMX")
        ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help='override a config value, e.g. --set run.max_frames=10 '
                             '(prefix studio. for studio.toml)')
        ap.add_argument("-v", "--verbose", action="store_true")
        self.args = ap.parse_args()

        try:
            self.studio, self.cfg = load_configs(self.args.config, self.args.studio, self.args.set)
        except ConfigError as e:
            print(f"CONFIG ERROR: {e}")
            sys.exit(2)

        profiles.apply(self.studio)
        logdir = self.studio.section("logging").opt("log_dir", "logs")
        if not os.path.isabs(logdir):
            profiles.apply(self.studio)
        logdir = os.path.join(BASE_DIR, logdir)
        self.log_base = setup_logging(logdir, name, self.args.verbose)
        self.csv = CsvLog(self.log_base + ".csv", CSV_FIELDS)

        t = self.studio.section("timing")
        self.latency = float(t.opt("shutter_latency_ms", 150)) / 1000.0
        self.jitter = float(t.opt("jitter_ms", 60)) / 1000.0
        self.window_extra = float(t.opt("window_extra_ms", 20)) / 1000.0
        self.transfer_timeout = float(self.studio.section("dcc").opt("transfer_timeout_s", 20))

        if needs_liveview == "auto":  # scripts whose trigger can be interval or motion
            needs_liveview = str(self.cfg.section("trigger").opt("mode", "interval")).lower() == "motion"
        cam = self.cfg.section("camera")
        self.capture_command = cam.opt("capture_command", "capturenoaf")
        if str(self.capture_command).lower() == "liveview_capture" and t.opt("liveview_latency_ms") is not None:
            # live view capture has its own delay (D7000: ~470 ms vs ~200 ms normal capture)
            self.latency = float(t.liveview_latency_ms) / 1000.0
            self.jitter = float(t.opt("liveview_jitter_ms", t.opt("jitter_ms", 60))) / 1000.0
        self.restart_lv = bool(cam.opt("restart_liveview_after_capture", False)) and needs_liveview
        self.needs_liveview = needs_liveview

        self.mock = None
        self.engine = None
        self.detector = None
        self.frame = 0
        self.t_start = now()
        self.exposure_s = 0.004
        self.active_job = None
        self._warned_inside = False
        self._smoke_last = now()
        self._jobs = []
        self._loggers = []

        if not self.studio.dmx.opt("enabled", False):
            self.args.no_dmx = True
        if not self.args.mock and not self.args.no_dmx:
            profiles.require(self.studio, self.capture_command)
            if self.studio.dmx.driver == "dummy" or not self.studio.dmx.port:
                raise ValueError("Configure the DMX driver and port before enabling output.")
        self._init_hardware()

    # ------------------------------------------------ setup
    def _init_hardware(self):
        try:
            offline = self.args.mock or self.args.no_dmx
            fixtures = [] if offline else make_fixtures(self.studio)
            driver = make_driver(self.studio.section("dmx"), force_dummy=offline)
            self.fixtures = fixtures
            self.engine = LightEngine(driver, fixtures, self.studio.section("dmx").opt("refresh_hz", 40),
                                      self.studio.section("smoke"))
            self.engine.start()
        except DMXError as e:
            log.error(f"DMX: {e}")
            sys.exit(3)

        url = self.studio.section("dcc").opt("url", "http://127.0.0.1:5513")
        if self.args.mock:
            from .mock import MockDCC
            folder = os.path.join(os.path.dirname(self.log_base), f"mock_session_{self.name}")
            self.mock = MockDCC(folder, light_probe=lambda: 0.5).start()
            url = self.mock.url
            log.info("MOCK MODE - fake camera, no DMX hardware")
        self.dcc = DCC(url, float(self.studio.section("dcc").opt("timeout_s", 5)))

    def setup(self):
        """Connect, set session folder/template and exposure, start live view if needed."""
        try:
            self.dcc.ping()
        except DCCError as e:
            log.error(str(e))
            self.close()
            sys.exit(4)
        sc = self.cfg.section("session")
        folder = sc.opt("folder", "")
        if self.mock:
            folder = self.mock.settings["session.folder"]
        if folder:
            self.dcc.set("session.folder", folder)
        if sc.opt("filename_template", ""):
            self.dcc.set("session.filenametemplate", sc.filename_template)
        cam = self.cfg.section("camera")
        self.dcc.set_exposure(cam.opt("shutter", ""), cam.opt("iso", ""), cam.opt("aperture", ""))
        exp = None
        try:
            exp = self.dcc.get_exposure_seconds()
        except DCCError:
            pass
        self.exposure_s = exp or 0.004
        if self.needs_liveview:
            self.dcc.liveview_start()
            time.sleep(1.0)
        log.info(f"=== {self.name} === exposure {fmt_shutter(self.exposure_s)}, capture: {self.capture_command}, "
                 f"latency {self.latency * 1000:.0f} ms +/- {self.jitter * 1000:.0f} ms")
        log.info(f"Log: {self.log_base}.csv   (Ctrl+C to stop)")

    def start_motion(self):
        self.detector = MotionDetector(self.dcc, self.cfg.section("motion"))
        self.detector.start()
        return self.detector

    def ensure_liveview(self):
        if self.detector and self.detector.stalled():
            log.info("Live view stalled - restarting it")
            self.dcc.liveview_start()
            self.detector.last_frame_t = now()

    # ------------------------------------------------ light scheduling
    def light_window(self, t_send, sync, exposure=None):
        """(start, duration) for the light relative to a capture sent at t_send."""
        exp = self.exposure_s if exposure is None else exposure
        t_open = t_send + self.latency
        margin = self.jitter + self.window_extra
        if sync == "window":
            return t_open - margin, exp + 2 * margin
        if sync == "inside":
            dur = exp - 2 * margin
            if dur >= 0.03:
                return t_open + margin, dur
            if not self._warned_inside:
                log.warning(f"Exposure {fmt_shutter(exp)} is too short for 'inside' sync with "
                            f"{self.jitter * 1000:.0f} ms jitter - flashes may miss. Use a slower shutter.")
                self._warned_inside = True
            return t_open + exp / 2 - 0.015, 0.03
        return None

    def schedule_light(self, program, start, duration, prio=10):
        if program is not None and duration > 0:
            self.engine.schedule(program, start, duration, prio=prio)

    # ------------------------------------------------ capture
    def camera_busy(self):
        return self.active_job is not None and self.active_job.is_alive()

    def plan_capture(self, t_send, program=None, sync="window", trigger="", detail="", light_name=""):
        """Schedule a capture at t_send (future) with its light. Returns the job (non-blocking)."""
        if self.cancel is not None and self.cancel.is_set():
            raise KeyboardInterrupt
        prev = self.dcc.last_captured()
        # the HTTP call above can be slow: never anchor the light to a send time already past
        t_send = max(t_send, now() + 0.005)
        if sync in ("window", "inside") and program is not None:
            w = self.light_window(t_send, sync)
            if w:
                self.schedule_light(program, *w)
        self.frame += 1
        job = CaptureJob(self, prev, t_send, {"trigger": trigger, "detail": detail, "sync": sync,
                                              "light": light_name, "frame": self.frame})
        job.start()
        self.active_job = job
        self._jobs.append(job)
        lt = threading.Thread(target=self._log_job, args=(job,), daemon=True)
        lt.start()
        self._loggers.append(lt)
        return job

    def flush(self, timeout=None):
        """Wait until all pending captures have arrived and are logged."""
        t = timeout if timeout is not None else self.exposure_s + self.transfer_timeout
        for th in list(self._jobs) + list(self._loggers):
            if th.is_alive():
                th.join(timeout=t)

    def shoot(self, program=None, sync="window", trigger="", detail="", light_name="", wait=True):
        """Capture right now with light synced to the exposure."""
        job = self.plan_capture(now() + 0.01, program, sync, trigger, detail, light_name)
        if wait:
            job.join()
        return job

    def _log_job(self, job):
        job.join()
        i = job.info
        self.csv.row(frame=i["frame"], t=f"{(job.t_sent or 0) - self.t_start:.3f}", trigger=i["trigger"],
                     detail=i["detail"], sync=i["sync"], light=i["light"], exposure=fmt_shutter(self.exposure_s),
                     file=job.file or "", status=job.status)
        log.info(f"#{i['frame']:04d} {i['trigger']:<10} {i['detail']:<28} -> {job.file or job.status}")

    # ------------------------------------------------ smoke
    def smoke_start(self):
        sm = self.cfg.section("smoke")
        if str(sm.opt("mode", "off")).lower() != "off":
            self._smoke_burst(sm)

    def smoke_tick(self):
        """Call once per loop/frame. Fires a burst when due (blocks for burst + settle)."""
        sm = self.cfg.section("smoke")
        mode = str(sm.opt("mode", "off")).lower()
        every = float(sm.opt("every", 0))
        due = (mode == "every_frames" and every > 0 and self.frame > 0 and self.frame % int(every) == 0
               and getattr(self, "_smoke_frame", -1) != self.frame)
        due = due or (mode == "every_seconds" and every > 0 and now() - self._smoke_last >= every)
        if due:
            self._smoke_frame = self.frame
            self._smoke_burst(sm)
            return True
        return False

    def _smoke_burst(self, sm):
        burst, settle = float(sm.opt("burst_s", 2.0)), float(sm.opt("settle_s", 4.0))
        if self.detector:
            self.detector.pause()
        if self.engine.smoke_burst(now(), burst):
            log.info(f"Smoke burst {burst:g}s, settling {settle:g}s")
            time.sleep(burst + settle)
        self._smoke_last = now()
        if self.detector:
            self.detector.resume()

    # ------------------------------------------------ run control
    def should_stop(self):
        if self.cancel is not None and self.cancel.is_set():
            return True
        if getattr(self, "_stopping", False):
            return True
        run = self.cfg.section("run")
        mf, mm = int(run.opt("max_frames", 0)), float(run.opt("max_minutes", 0))
        reason = None
        if mf > 0 and self.frame >= mf:
            reason = "max_frames reached"
        elif mm > 0 and now() - self.t_start >= mm * 60:
            reason = "max_minutes reached"
        if reason:
            self._stopping = True
            log.info(reason)
            return True
        return False

    def close(self):
        for j in self._jobs:
            if j.is_alive():
                j.join(timeout=self.exposure_s + 5)
        time.sleep(0.2)  # let job loggers finish
        if self.detector:
            self.detector.stop()
        if self.needs_liveview and self.cfg.section("camera").opt("stop_liveview_at_end", True):
            self.dcc.liveview_stop()
        if self.engine:
            self.engine.stop()
        self.csv.close()
        if self.mock:
            self.mock.stop()
        log.info(f"Done: {self.frame} frames. Log: {self.log_base}.csv")

    def run(self, loop_fn):
        """Standard wrapper: setup, run loop_fn(self), always clean up (blackout)."""
        try:
            self.setup()
            loop_fn(self)
        except KeyboardInterrupt:
            log.info("Stopped by user (Ctrl+C)")
        except (DCCError, ConfigError) as e:
            log.error(str(e))
        finally:
            self.close()


def resolve_path(p):
    if not p:
        return p
    return p if os.path.isabs(p) or ":" in p[:3] else os.path.join(BASE_DIR, p)
