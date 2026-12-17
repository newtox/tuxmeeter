import json

from .constants import (
    BAND_DEFAULTS,
    BUSES,
    CONFIG_DIR,
    CONFIG_FILE,
    DEFAULT_ROUTES,
    HW_BUSES,
    INPUTS,
    VIRT_BUSES,
    VIRT_INPUTS,
)

BAND_TYPES = ("peak", "lowshelf", "highshelf", "highpass", "lowpass", "bandpass", "notch")
MAX_BANDS = 32
PRESETS_DIR = CONFIG_DIR / "presets"
BUFFER_SIZES = (0, 256, 512, 1024, 2048)
DEFAULT_BUFFER = 512
THEMES = ("dark", "light", "system")


def new_band(kind="peak", freq=1000.0, gain=0.0, q=1.0, on=True):
    return {"type": kind, "freq": freq, "gain": gain, "q": q, "on": on}


def default_eq():
    return {"enabled": False, "preamp": 0.0,
            "bands": [new_band(t, f, g, q, on) for t, f, g, q, on in BAND_DEFAULTS]}


def normalize_band(band):
    """Checks a band from the config file and keeps its values in range.
    Returns None if the band can't be read.
    """
    if not isinstance(band, dict):
        return None
    try:
        kind = band.get("type", "peak")
        return {
            "type": kind if kind in BAND_TYPES else "peak",
            "freq": min(max(float(band.get("freq", 1000.0)), 10.0), 22000.0),
            "gain": min(max(float(band.get("gain", 0.0)), -30.0), 30.0),
            "q": min(max(float(band.get("q", 1.0)), 0.05), 30.0),
            "on": bool(band.get("on", True)),
        }
    except (TypeError, ValueError):
        return None


def normalize_eq(eq, keep_enabled=None):
    """Checks an EQ from the config file and fills in what's missing.

    Args:
        eq: The EQ as stored.
        keep_enabled: Use this on/off state instead of the stored one, e.g. when loading a preset.
    """
    out = default_eq()
    if not isinstance(eq, dict):
        return out
    out["enabled"] = bool(eq.get("enabled", False)) if keep_enabled is None else keep_enabled
    try:
        out["preamp"] = min(max(float(eq.get("preamp", 0.0)), -30.0), 30.0)
    except (TypeError, ValueError):
        out["preamp"] = 0.0
    if isinstance(eq.get("bands"), list):
        out["bands"] = [b for b in map(normalize_band, eq["bands"]) if b][:MAX_BANDS]
    return out


def normalize_effects(items):
    """Checks the effect list from the config file. Unknown effects and a second EQ are dropped."""
    from .effects import normalize_effect_cfg

    if not isinstance(items, list):
        return []
    out, has_eq = [], False
    for fx in map(normalize_effect_cfg, items):
        if not fx or (fx["type"] == "eq" and has_eq):
            continue
        has_eq = has_eq or fx["type"] == "eq"
        out.append(fx)
    return out


def default_channel(key):
    """The default settings of a channel. Inputs also get routes and solo, virtual inputs an app list."""
    ch = {"name": "", "enabled": True, "device": "", "gain_db": 0.0, "mute": False, "monitor": False,
          "eq": default_eq(), "effects": []}
    if key in INPUTS:
        ch["routes"] = list(DEFAULT_ROUTES[key])
        ch["solo"] = False
    if key in VIRT_INPUTS:
        ch["apps"] = []
    return ch


def channel_cfg(cfg, key):
    """The config of an input or bus by its key."""
    return cfg["inputs"][key] if key in INPUTS else cfg["buses"][key]


def is_enabled(cfg, key):
    return bool(channel_cfg(cfg, key).get("enabled", True))


HIDDEN_BY_DEFAULT = ("HW3", "A3", "A4", "A5", "B3")


def default_config():
    """The settings for a fresh install. Rarely used channels start hidden."""
    cfg = {"language": "en", "theme": "dark", "buffer": DEFAULT_BUFFER, "menu_entry_asked": False,
           "close_to_tray": True, "tray_hint_shown": False, "window": None,
           "defaults": {"sink": None, "source": None}, "update_check": True, "skipped_version": "",
           "monitor": {"bus": "A1", "gain_db": -6.0},
           "inputs": {k: default_channel(k) for k in INPUTS}, "buses": {k: default_channel(k) for k in BUSES}}
    for key in HIDDEN_BY_DEFAULT:
        channel_cfg(cfg, key)["enabled"] = False
    return cfg


def merge_config(stored, base=None):
    """Takes the valid values from a stored config over the defaults.
    Unknown fields and values of the wrong type are ignored, so an old or broken file still loads.

    Args:
        stored: The config as read from the file.
        base: The config to merge into, the defaults if not given.
    """
    cfg = base or default_config()
    if not isinstance(stored, dict):
        return cfg
    if isinstance(stored.get("language"), str):
        cfg["language"] = stored["language"]
    if stored.get("buffer") in BUFFER_SIZES:
        cfg["buffer"] = stored["buffer"]
    if stored.get("theme") in THEMES:
        cfg["theme"] = stored["theme"]
    defaults = stored.get("defaults") if isinstance(stored.get("defaults"), dict) else {}
    for kind, keys in (("sink", VIRT_INPUTS), ("source", VIRT_BUSES)):
        if defaults.get(kind) in keys:
            cfg["defaults"][kind] = defaults[kind]
    window = stored.get("window")
    if isinstance(window, list) and len(window) == 2 and all(isinstance(v, int) and v > 0 for v in window):
        cfg["window"] = list(window)
    if isinstance(stored.get("skipped_version"), str):
        cfg["skipped_version"] = stored["skipped_version"]
    for flag in ("menu_entry_asked", "close_to_tray", "tray_hint_shown", "update_check"):
        cfg[flag] = bool(stored.get(flag, cfg[flag]))
    monitor = stored.get("monitor")
    if isinstance(monitor, dict):
        if monitor.get("bus") in HW_BUSES:
            cfg["monitor"]["bus"] = monitor["bus"]
        if isinstance(monitor.get("gain_db"), int | float):
            cfg["monitor"]["gain_db"] = min(max(float(monitor["gain_db"]), -60.0), 12.0)
    for group in ("inputs", "buses"):
        saved_group = stored.get(group) if isinstance(stored.get(group), dict) else {}
        for key, ch in cfg[group].items():
            saved = saved_group.get(key) if isinstance(saved_group.get(key), dict) else {}
            for field, value in saved.items():
                if field == "eq":
                    ch["eq"] = normalize_eq(value)
                elif field == "effects":
                    ch["effects"] = normalize_effects(value)
                elif field in ch and isinstance(value, type(ch[field])):
                    ch[field] = value
                elif field == "gain_db" and isinstance(value, int | float):
                    ch[field] = float(value)
    return cfg


def load_config():
    """Loads the config file, or the defaults if it's missing or broken."""
    try:
        stored = json.loads(CONFIG_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return default_config()
    return merge_config(stored)


def _stored(key):
    """A single value from the config file, without loading the whole config. None if it can't be read."""
    try:
        return json.loads(CONFIG_FILE.read_text("utf-8")).get(key)
    except (OSError, ValueError, AttributeError):
        return None


def load_language():
    """The stored language, needed before the window is built."""
    language = _stored("language")
    return language if isinstance(language, str) else "en"


def load_theme():
    """The stored theme, needed before the window is built."""
    value = _stored("theme")
    return value if value in THEMES else "dark"


def load_buffer():
    """The stored buffer size, needed before the audio engine starts."""
    value = _stored("buffer")
    return value if value in BUFFER_SIZES else DEFAULT_BUFFER


def save_config(cfg):
    """Saves the config. Writes to a temporary file first, so a crash can't leave a half-written config."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), "utf-8")
    tmp.replace(CONFIG_FILE)
