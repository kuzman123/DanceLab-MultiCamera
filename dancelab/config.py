"""TOML config loading with attribute access and --set overrides."""
import os

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # Python 3.10: pip install tomli
    import tomli as tomllib


class ConfigError(Exception):
    pass


class Cfg(dict):
    """dict with attribute access: cfg.camera.shutter"""

    def __init__(self, data=None, path=""):
        super().__init__()
        self._path = path
        for k, v in (data or {}).items():
            if isinstance(v, dict):
                v = Cfg(v, f"{path}{k}.")
            elif isinstance(v, list):
                v = [Cfg(x, f"{path}{k}[{i}].") if isinstance(x, dict) else x for i, x in enumerate(v)]
            self[k] = v

    def __getattr__(self, k):
        if k.startswith("_"):
            raise AttributeError(k)
        try:
            return self[k]
        except KeyError:
            raise ConfigError(f"Missing config key '{self._path}{k}'") from None

    def opt(self, k, default=None):
        return self.get(k, default)

    def section(self, k):
        v = self.get(k)
        return v if isinstance(v, Cfg) else Cfg({}, f"{self._path}{k}.")


def load_toml(path):
    if not os.path.exists(path):
        raise ConfigError(f"Config file not found: {path}")
    with open(path, "rb") as f:
        try:
            return tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"Syntax error in {path}: {e}\n  Hint: text values need quotes, "
                              f"e.g. shutter = \"1/250\", folder = \"C:/DanceLab/Shots\"") from None


def _parse_value(text):
    try:
        return tomllib.loads(f"v = {text}")["v"]
    except Exception:
        return text  # plain string


def apply_override(data, assignment):
    """'camera.shutter="1/2"' -> data['camera']['shutter'] = '1/2'"""
    if "=" not in assignment:
        raise ConfigError(f"--set needs key=value, got '{assignment}'")
    key, val = assignment.split("=", 1)
    parts = key.strip().split(".")
    d = data
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = _parse_value(val.strip())


def load_configs(script_cfg_path, studio_path, overrides=()):
    studio = load_toml(studio_path)
    script = load_toml(script_cfg_path)
    for o in overrides or ():
        if o.startswith("studio."):
            apply_override(studio, o[len("studio."):])
        else:
            apply_override(script, o)
    return Cfg(studio), Cfg(script)
