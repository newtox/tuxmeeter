import json

from .constants import BAND_DEFAULTS, BUSES, CONFIG_DIR, CONFIG_FILE, DEFAULT_ROUTES, INPUTS, VIRT_INPUTS


def default_eq():
    return {"enabled": False, "bands": [
        {"type": t, "freq": f, "gain": g, "q": q, "on": on} for t, f, g, q, on in BAND_DEFAULTS]}


def default_channel(key):
    ch = {"name": "", "device": "", "gain_db": 0.0, "mute": False, "eq": default_eq()}
    if key in INPUTS:
        ch["routes"] = list(DEFAULT_ROUTES[key])
    if key in VIRT_INPUTS:
        ch["apps"] = []
    return ch


def load_config():
    cfg = {"language": "en", "menu_entry_asked": False, "inputs": {k: default_channel(k) for k in INPUTS},
           "buses": {k: default_channel(k) for k in BUSES}}
    try:
        stored = json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return cfg
    if isinstance(stored.get("language"), str):
        cfg["language"] = stored["language"]
    cfg["menu_entry_asked"] = bool(stored.get("menu_entry_asked", False))
    for group in ("inputs", "buses"):
        for key, ch in cfg[group].items():
            saved = stored.get(group, {}).get(key, {})
            for field, value in saved.items():
                if field == "eq":
                    ch["eq"]["enabled"] = bool(value.get("enabled", False))
                    for band, sb in zip(ch["eq"]["bands"], value.get("bands", []), strict=False):
                        band.update({k: sb[k] for k in band if k in sb})
                elif field in ch:
                    ch[field] = value
    return cfg


def save_config(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
    tmp.replace(CONFIG_FILE)
