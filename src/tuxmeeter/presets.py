import json
import math
import re
from pathlib import Path

from . import __version__
from .config import MAX_BANDS, merge_config, new_band, normalize_effects, normalize_eq
from .effects import REGISTRY, normalize_effect_cfg
from .i18n import tr

EQ_FORMAT = "tuxmeeter-eq"
EFFECTS_FORMAT = "tuxmeeter-effects"
SETTINGS_FORMAT = "tuxmeeter-settings"


class PresetError(ValueError):
    pass


def _write_json(path, payload):
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", "utf-8")


def _read(path):
    """Reads a text file, falling back to Latin-1 for files that aren't UTF-8."""
    try:
        return Path(path).read_text("utf-8-sig")
    except UnicodeDecodeError:
        return Path(path).read_text("latin-1")


def _read_json(text):
    """Parses JSON, or returns None if the text isn't JSON."""
    try:
        return json.loads(text)
    except ValueError:
        return None


APO_TYPES = {
    "PK": "peak", "PEQ": "peak", "MODAL": "peak",
    "LS": "lowshelf", "LSC": "lowshelf", "LSQ": "lowshelf",
    "HS": "highshelf", "HSC": "highshelf", "HSQ": "highshelf",
    "LP": "lowpass", "LPQ": "lowpass",
    "HP": "highpass", "HPQ": "highpass",
    "BP": "bandpass", "NO": "notch",
}
APO_EXPORT = {"peak": "PK", "lowshelf": "LSC", "highshelf": "HSC", "lowpass": "LPQ", "highpass": "HPQ",
              "bandpass": "BP", "notch": "NO"}
DEFAULT_Q = {"peak": 1.0, "lowshelf": 0.707, "highshelf": 0.707, "lowpass": 0.707, "highpass": 0.707,
             "bandpass": 1.0, "notch": 4.0}
APO_FILTER = re.compile(
    r"^\s*Filter\s*\d*\s*:\s*(ON|OFF)\s+([A-Z]+)(?:\s+\d+\s*dB)?\s+Fc\s+([\d.]+)\s*(?:Hz)?"
    r"(?:\s+Gain\s+([-+\d.]+)\s*dB)?(?:\s+Q\s+([\d.]+))?(?:\s+BW\s+Oct\s+([\d.]+))?",
    re.IGNORECASE,
)
APO_PREAMP = re.compile(r"^\s*Preamp\s*:\s*([-+\d.]+)\s*dB", re.IGNORECASE)


def parse_apo(text):
    """Reads an Equalizer APO / AutoEQ text file.
    Filters without Q get it from their bandwidth or a default per type.

    Raises:
        PresetError: If the text has no filters and no preamp.
    """
    bands, preamp = [], 0.0
    for line in text.splitlines():
        m = APO_PREAMP.match(line)
        if m:
            preamp += float(m.group(1))
            continue
        m = APO_FILTER.match(line)
        if not m:
            continue
        state, code, freq, gain, q, bw = m.groups()
        kind = APO_TYPES.get(code.upper())
        if kind is None:
            continue
        if q:
            q_value = float(q)
        elif bw:
            factor = 2 ** float(bw)
            q_value = math.sqrt(factor) / (factor - 1)
        else:
            q_value = DEFAULT_Q[kind]
        bands.append(new_band(kind, float(freq), float(gain or 0.0), q_value, state.upper() == "ON"))
    if not bands and preamp == 0.0:
        raise PresetError("no filters found")
    return {"enabled": True, "preamp": preamp, "bands": bands}


def format_apo(eq):
    """Writes the EQ in Equalizer APO's text format."""
    lines = [f"Preamp: {eq.get('preamp', 0.0):.1f} dB"]
    for i, band in enumerate(eq["bands"], 1):
        state = "ON" if band.get("on", True) else "OFF"
        code = APO_EXPORT[band["type"]]
        line = f"Filter {i}: {state} {code} Fc {band['freq']:g} Hz"
        if band["type"] in ("peak", "lowshelf", "highshelf"):
            line += f" Gain {band['gain']:.1f} dB"
        line += f" Q {band['q']:.3f}"
        lines.append(line)
    return "\n".join(lines) + "\n"


EE_TYPES = {
    "bell": "peak", "lo-shelf": "lowshelf", "hi-shelf": "highshelf", "lo-pass": "lowpass",
    "hi-pass": "highpass", "bandpass": "bandpass", "notch": "notch", "resonance": "peak",
    "ladder-pass": "lowpass", "ladder-rej": "notch",
}


def _ee_root(data):
    """The output or input section of an EasyEffects preset, or None if it isn't one."""
    for key in ("output", "input"):
        if isinstance(data.get(key), dict):
            return data[key]
    return None


def parse_easyeffects_eq(data):
    """Reads the first equalizer of an EasyEffects preset. Only the left channel is used.

    Raises:
        PresetError: If it isn't an EasyEffects preset or has no equalizer.
    """
    root = _ee_root(data)
    if root is None:
        raise PresetError("not an EasyEffects preset")
    key = next((k for k in root.get("plugins_order", []) if k.startswith("equalizer")), None)
    key = key or next((k for k in root if k.startswith("equalizer")), None)
    if key is None:
        raise PresetError("the preset has no equalizer")
    eq_data = root[key]
    side = eq_data.get("left") or eq_data
    count = int(eq_data.get("num-bands", len([k for k in side if k.startswith("band")])))
    bands = []
    for i in range(count):
        band = side.get(f"band{i}")
        if not isinstance(band, dict):
            continue
        kind = EE_TYPES.get(str(band.get("type", "Bell")).lower())
        if kind is None:
            continue
        bands.append(new_band(kind, float(band.get("frequency", 1000.0)), float(band.get("gain", 0.0)),
                              float(band.get("q", DEFAULT_Q[kind])), not band.get("mute", False)))
    preamp = float(eq_data.get("input-gain", 0.0)) + float(eq_data.get("output-gain", 0.0))
    return {"enabled": not eq_data.get("bypass", False), "preamp": preamp, "bands": bands}


def import_eq(path):
    """Imports an EQ from a TuxMeeter preset, an EasyEffects preset or an Equalizer APO file.

    Raises:
        PresetError: If the file can't be read as any of them.
    """
    text = _read(path)
    data = _read_json(text)
    if isinstance(data, dict):
        if data.get("format") == EQ_FORMAT:
            eq = data.get("eq")
        elif _ee_root(data) is not None:
            eq = parse_easyeffects_eq(data)
        elif "bands" in data:
            eq = data
        else:
            raise PresetError("unknown preset format")
    else:
        eq = parse_apo(text)
    if len(eq.get("bands", [])) > MAX_BANDS:
        eq["bands"] = eq["bands"][:MAX_BANDS]
    return normalize_eq(eq, keep_enabled=True)


def export_eq(eq, path):
    """Exports the EQ, as Equalizer APO text for .txt files and as a TuxMeeter preset otherwise."""
    path = Path(path)
    if path.suffix.lower() == ".txt":
        path.write_text(format_apo(eq), "utf-8")
    else:
        _write_json(path, {"format": EQ_FORMAT, "version": 1, "app_version": __version__,
                           "eq": normalize_eq(eq)})


EE_EFFECTS = {
    "compressor": "compressor", "gate": "gate", "expander": "expander", "limiter": "limiter",
    "maximizer": "maximizer", "autogain": "agc", "deesser": "deesser", "bass_enhancer": "bass_enhancer",
    "bass_loudness": "bass_loudness", "loudness": "bass_loudness", "exciter": "exciter",
    "crystalizer": "crystalizer", "crusher": "crusher", "crossfeed": "crossfeed", "delay": "delay",
    "reverb": "reverb", "pitch": "pitch", "filter": "filter", "stereo_tools": "stereo_tools",
    "multiband_compressor": "multiband_compressor", "multiband_gate": "multiband_gate",
    "rnnoise": "rnnoise", "deepfilternet": "rnnoise", "speex": "noise_reduction",
    "voice_suppressor": "voice_suppressor",
}
EE_PARAM_ALIASES = {
    "limiter": {"threshold": "ceiling"},
    "gate": {"curve-threshold": "threshold", "reduction": "range"},
    "expander": {"curve-threshold": "threshold"},
    "deesser": {"f1-freq": "freq"},
    "bass_enhancer": {"scope": "freq"},
    "exciter": {"scope": "freq"},
    "filter": {"frequency": "freq"},
    "pitch": {"cents": "cents"},
    "rnnoise": {"vad-thres": "vad", "release": "hold"},
}


def parse_easyeffects_effects(data):
    """Reads the effect chain of an EasyEffects preset in its order.
    Effects TuxMeeter doesn't have are skipped, parameter names are mapped where they differ.

    Raises:
        PresetError: If it isn't an EasyEffects preset.
    """
    root = _ee_root(data)
    if root is None:
        raise PresetError("not an EasyEffects preset")
    chain = []
    for key in root.get("plugins_order", []):
        if key.startswith("equalizer"):
            chain.append({"type": "eq"})
            continue
        kind = EE_EFFECTS.get(key.split("#")[0])
        plugin = root.get(key)
        if kind is None or not isinstance(plugin, dict):
            continue
        aliases = EE_PARAM_ALIASES.get(kind, {})
        params = {}
        for name, value in plugin.items():
            target = aliases.get(name, name.replace("-", "_"))
            if isinstance(value, int | float) and not isinstance(value, bool):
                params[target] = abs(value) if target == "knee" else value
        cfg = normalize_effect_cfg({"type": kind, "enabled": not plugin.get("bypass", False), "params": params})
        if cfg:
            chain.append(cfg)
    return chain


def import_effects(path):
    """Imports an effect chain from a TuxMeeter or EasyEffects preset.

    Raises:
        PresetError: If the file isn't one of them.
    """
    data = _read_json(_read(path))
    if not isinstance(data, dict):
        raise PresetError("not a JSON file")
    if data.get("format") == EFFECTS_FORMAT:
        return normalize_effects(data.get("effects"))
    if _ee_root(data) is not None:
        return parse_easyeffects_effects(data)
    if isinstance(data.get("effects"), list):
        return normalize_effects(data["effects"])
    raise PresetError("unknown preset format")


def export_effects(effects, path):
    _write_json(path, {"format": EFFECTS_FORMAT, "version": 1, "app_version": __version__,
                       "effects": normalize_effects(effects)})


def import_settings(path):
    """Imports all settings from a TuxMeeter settings file.

    Raises:
        PresetError: If it isn't one.
    """
    data = _read_json(_read(path))
    if not isinstance(data, dict) or data.get("format") != SETTINGS_FORMAT:
        raise PresetError("not a TuxMeeter settings file")
    return merge_config(data.get("settings"))


def export_settings(cfg, path):
    _write_json(path, {"format": SETTINGS_FORMAT, "version": 1, "app_version": __version__, "settings": cfg})


def effect_name(kind):
    """The name of an effect type as shown in the UI."""
    if kind == "eq":
        return tr("Equalizer")
    cls = REGISTRY.get(kind)
    return cls.name if cls else kind
