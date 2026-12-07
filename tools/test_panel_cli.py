"""Regression checks for independent CLI use and cancellation. Mock devices only."""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dancelab.session import CaptureJob

def check(script):
    with tempfile.TemporaryDirectory() as folder:
        args = [sys.executable, str(script), '--mock']
        for setting in ['studio.logging.log_dir='+Path(folder).as_posix(), 'run.max_frames=1',
                        'timing.start_delay_s=0.1', 'trigger.start_delay_s=0.1',
                        'trigger.arm_delay_s=0', 'trigger.show_meter=false',
                        'motion.method=greenscreen', 'take.frames=1', 'light.countdown_blinks=0']:
            args.extend(['--set', setting])
        p = subprocess.run(args, cwd=ROOT, input='\n', capture_output=True, text=True, timeout=30)
        assert p.returncode == 0 and 'Done: 1 frames' in p.stdout, (p.stdout,p.stderr)
        print(script.name, 'OK', flush=True)

if __name__=='__main__':
    cancel = threading.Event()
    job = CaptureJob(SimpleNamespace(cancel=cancel), None, time.perf_counter()+10, {})
    job.start()
    cancel.set()
    job.join(1)
    assert job.status == 'cancelled'
    print('Scheduled capture cancelled before shutter', flush=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(check,sorted(ROOT.glob('0*.py'))))

