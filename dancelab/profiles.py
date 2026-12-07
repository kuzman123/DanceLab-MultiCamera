"""Manual camera selection. Only measured modes can drive synchronized hardware."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "camera_profiles.json"
NORMAL = "capturenoaf"
LIVE = "liveview_capture"

def database():
    if not STORE.exists():
        return {"active": "", "profiles": {}}
    return json.loads(STORE.read_text(encoding="utf8"))

def save(db):
    temp = STORE.with_suffix(".tmp")
    temp.write_text(json.dumps(db, indent=2), encoding="utf8")
    temp.replace(STORE)

def apply(studio):
    db = database()
    name = db["active"]
    profile = db["profiles"].get(name, {})
    studio["camera_profile"] = {"name": name, "modes": list(profile)}
    for cmd, keys in [(NORMAL, ("shutter_latency_ms","jitter_ms")), (LIVE, ("liveview_latency_ms","liveview_jitter_ms"))]:
        if cmd in profile:
            result = profile[cmd]
            if result.get("validation",{}).get("status")!="PASS":
                studio["camera_profile"]["modes"].remove(cmd)
                continue
            studio["timing"][keys[0]] = result["latency_ms"]
            studio["timing"][keys[1]] = result["jitter_ms"]
            studio["camera_profile"][cmd] = result["cycle_s"]
            studio["camera_profile"][cmd+"_revision"] = result["measured"]
    return studio

def require(studio, command):
    if command not in studio["camera_profile"]["modes"]:
        raise ValueError(f"No calibration for {command}. Run Calibrate Camera.bat and restart the panel.")
