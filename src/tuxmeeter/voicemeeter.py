import html
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .config import MAX_BANDS, default_config, new_band, normalize_effects, normalize_eq
from .constants import BUSES, HW_BUSES, HW_INPUTS, VIRT_BUSES, VIRT_INPUTS
from .i18n import tr

ELEMENT = re.compile(r"<(\w+)\b([^<>]*?)/?>")
ATTR = re.compile(r"""(\w+)\s*=\s*(?:'([^']*)'|"([^"]*)")""")
TEXT = re.compile(r"<(\w+)>([^<]*)</\1>")
EQ_TYPES = {0: "peak", 1: "notch", 2: "bandpass", 3: "lowpass", 4: "highpass", 5: "lowshelf", 6: "highshelf"}
STOPWORDS = {
    "audio", "analog", "stereo", "mono", "digital", "digitale", "device", "output", "input", "high", "definition",
    "headset", "headphones", "kopfhorer", "microphone", "mikrofon", "mic", "speakers", "lautsprecher", "usb", "and",
    "the", "audioschnittstelle", "interface", "alsa", "pci", "fallback", "pro", "hd", "line", "out", "in",
}


class VoicemeeterError(ValueError):
    pass


@dataclass
class ImportResult:
    cfg: dict
    notes: list = field(default_factory=list)
    unmatched: list = field(default_factory=list)


def _attrs(raw):
    """The attributes of an XML element as a dict, with entities decoded."""
    return {k: html.unescape(a or b) for k, a, b in ATTR.findall(raw)}


def _num(value, default=0.0):
    """Converts a value to float, or returns default if it isn't a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _section(text, tag):
    """The text between <tag> and </tag>, or an empty string if the tag is missing."""
    start = text.find(f"<{tag}>")
    end = text.find(f"</{tag}>", start)
    return text[start:end] if start >= 0 and end >= 0 else ""


def _elements(text, tag):
    """The attributes of all elements with this tag in the text. Voicemeeter's XML is read with regexes."""
    return [_attrs(m.group(2)) for m in ELEMENT.finditer(text) if m.group(1) == tag]


def _by_index(items):
    """Groups elements by their index attribute and merges elements with the same index."""
    out = {}
    for item in items:
        if "index" in item:
            out.setdefault(int(_num(item["index"])), {}).update(item)
    return out


def _eq_cells(section_text, tag):
    """The EQ bands per strip or bus, only from the first channel.

    Returns:
        A dict of index to a dict of cell number to the cell's attributes.
    """
    cells = {}
    for item in _elements(section_text, tag):
        if "cell" not in item or item.get("channel", "1") != "1":
            continue
        cells.setdefault(int(_num(item["index"])), {})[int(_num(item["cell"]))] = item
    return cells


def _tokens(text):
    """Splits a device name into lowercase words without accents and without generic words like "audio"."""
    text = (text or "").lower().replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return {t for t in re.split(r"[^a-z0-9]+", text) if len(t) >= 2 and t not in STOPWORDS}


def _similarity(source, target):
    """How well two sets of words match: the length of the words they share, also as prefixes."""
    score = 0
    for t in source:
        for u in target:
            if t == u or (min(len(t), len(u)) >= 4 and (t.startswith(u) or u.startswith(t))):
                score += min(len(t), len(u))
                break
    return score


def match_device(name, devices):
    """Finds the PipeWire device whose name best matches a device name from Voicemeeter.

    Args:
        name: The device name from Voicemeeter.
        devices: The PipeWire devices as (node name, description).

    Returns:
        The node name, or None if nothing matches well enough.
    """
    source = _tokens(name)
    best, best_score = None, 0
    for node, desc in devices:
        score = _similarity(source, _tokens(desc) | _tokens(node))
        if score > best_score:
            best, best_score = node, score
    return best if best_score >= 4 else None


def _routes(strip, available):
    """The buses a Voicemeeter strip sends to, as far as they exist in TuxMeeter."""
    routes = []
    for i, bus in enumerate(HW_BUSES, 1):
        if strip.get("busa" if i == 1 else f"busa{i}", strip.get(f"busa{i}")) == "1" and bus in available:
            routes.append(bus)
    for i, bus in enumerate(VIRT_BUSES, 1):
        if strip.get("busb" if i == 1 else f"busb{i}", strip.get(f"busb{i}")) == "1" and bus in available:
            routes.append(bus)
    return routes


def _eq(cells, enabled):
    """Turns Voicemeeter's EQ cells into a TuxMeeter EQ."""
    bands = []
    for _, cell in sorted(cells.items()):
        kind = EQ_TYPES.get(int(_num(cell.get("EQtype"), 0)), "peak")
        bands.append(new_band(kind, _num(cell.get("freq"), 1000.0), _num(cell.get("dblevel")),
                              _num(cell.get("Q"), 1.0), cell.get("EQon", "1") == "1"))
    return normalize_eq({"enabled": enabled, "preamp": 0.0, "bands": bands[:MAX_BANDS]})


def _tone_eq(strip):
    """Turns the strip's three-band tone control into an EQ. None if all three are at 0."""
    gains = [_num(strip.get(f"EQGain{i}")) for i in (1, 2, 3)]
    if not any(gains):
        return None
    return normalize_eq({"enabled": True, "preamp": 0.0, "bands": [
        new_band("lowshelf", 120, gains[0], 0.707), new_band("peak", 1000, gains[1], 0.7),
        new_band("highshelf", 6000, gains[2], 0.707)]})


def _strip_effects(strip, comp, gate, pitch):
    """Turns a strip's denoiser, gate, compressor, pitch, karaoke and mono settings into effects."""
    chain = []
    denoiser = _num(strip.get("denoiser_g"))
    if denoiser > 0 and strip.get("dn_bypass", "0") == "0":
        chain.append({"type": "noise_reduction", "params": {"reduction": min(40.0, denoiser * 4)}})
    if gate and _num(gate.get("thresin"), -60) > -59.9:
        chain.append({"type": "gate", "params": {
            "threshold": _num(gate.get("thresin")), "range": abs(_num(gate.get("damping"), -60)),
            "attack": _num(gate.get("attack"), 2), "hold": _num(gate.get("hold"), 100),
            "release": _num(gate.get("release"), 150)}})
    if comp and abs(_num(comp.get("gainin"))) > 0.01:
        chain.append({"type": "gain", "params": {"gain": _num(comp.get("gainin"))}})
    if comp and _num(comp.get("comprate"), 1) > 1.001:
        chain.append({"type": "compressor", "params": {
            "threshold": _num(comp.get("threshold"), -18), "ratio": _num(comp.get("comprate"), 1),
            "attack": _num(comp.get("attack"), 10), "release": _num(comp.get("release"), 150),
            "knee": _num(comp.get("knee")) * 12, "makeup": _num(comp.get("gainout"))}})
    if pitch and pitch.get("pitchon") == "1" and _num(pitch.get("drywet")) > 0 and _num(pitch.get("pitchvalue")):
        chain.append({"type": "pitch", "params": {"semitones": _num(pitch.get("pitchvalue")),
                                                  "mix": _num(pitch.get("drywet"))}})
    if strip.get("karaoke", "0") not in ("0", ""):
        chain.append({"type": "voice_suppressor", "params": {}})
    if strip.get("mono", "0") == "1":
        chain.append({"type": "stereo_tools", "params": {"mono": True}})
    return normalize_effects(chain)


def _app_key(label):
    """Uses a strip label as an app key if it looks like a program name, e.g. "discord". None otherwise."""
    label = label.strip()
    return label.lower() if re.fullmatch(r"[A-Za-z0-9._-]+", label) else None


def import_voicemeeter(path, sources=(), sinks=()):
    """Builds a TuxMeeter config from a Voicemeeter settings file: channel names, devices,
    volumes, routing, EQs and the effects that have a counterpart. Unused channels are hidden.

    Args:
        path: The Voicemeeter XML file.
        sources: The PipeWire input devices, to match the hardware inputs.
        sinks: The PipeWire output devices, to match the hardware buses.

    Returns:
        The config with notes on what was mapped or skipped, and the devices that couldn't be matched.

    Raises:
        VoicemeeterError: If it isn't a Voicemeeter file or has no channels.
    """
    try:
        raw = Path(path).read_text("utf-8-sig")
    except UnicodeDecodeError:
        raw = Path(path).read_text("latin-1")
    if "VBAudioVoicemeeterSettings" not in raw:
        raise VoicemeeterError(tr("This is not a Voicemeeter settings file."))

    devices = _section(raw, "VoiceMeeterDeviceConfiguration")
    params = raw[: raw.find("<VoiceMeeterBUSEQ>")] if "<VoiceMeeterBUSEQ>" in raw else raw
    labels = {tag: html.unescape(value).strip() for tag, value in TEXT.findall(params)}
    in_devs = _by_index(_elements(devices, "InputDev"))
    out_devs = _by_index(_elements(devices, "OutputDev"))
    strips = _by_index(_elements(params, "Strip"))
    comps = _by_index(_elements(params, "StripComp"))
    gates = _by_index(_elements(params, "StripGate"))
    pitches = _by_index(_elements(params, "StripPitch"))
    buses = _by_index(_elements(params, "Bus"))
    strip_eq = _eq_cells(_section(raw, "VoiceMeeterStripEQ"), "Strip")
    bus_eq = _eq_cells(_section(raw, "VoiceMeeterBUSEQ"), "Bus")

    n_hw = len(in_devs) or sum(1 for k in labels if re.fullmatch(r"LabelStrip\d+", k))
    n_vin = sum(1 for k in labels if re.fullmatch(r"LabelVirtualStrip\d+", k)) or max(0, len(strips) - n_hw)
    n_a = len(out_devs) or sum(1 for k in labels if re.fullmatch(r"LabelBus\d+", k))
    n_b = sum(1 for k in labels if re.fullmatch(r"LabelVirtualBus\d+", k)) or max(0, len(buses) - n_a)
    if not strips or not n_hw:
        raise VoicemeeterError(tr("No channels found in the file."))

    cfg = default_config()
    result = ImportResult(cfg)
    notes = result.notes

    def device_name(devs, i):
        name = devs.get(i, {}).get("name", "").strip()
        return "" if name in ("", "-") else name

    def used(i):
        s = strips.get(i, {})
        return bool(labels.get(f"LabelStrip{i}")) or s.get("EQon") == "1" or bool(_routes(s, BUSES))

    hw_sources = [i for i in range(1, n_hw + 1) if device_name(in_devs, i)]
    app_strips = [i for i in range(1, n_hw + 1) if not device_name(in_devs, i) and used(i)]
    virtual_sources = [("virtual", n_hw + i, i) for i in range(1, n_vin + 1)] + [("app", i, None) for i in app_strips]

    def fill(target, vm_index, label, device=None, device_list=()):
        """Copies a Voicemeeter strip's settings into an input channel and matches its device, if it has one."""
        s = strips.get(vm_index, {})
        target["name"] = label
        target["mute"] = s.get("mute") == "1"
        target["solo"] = s.get("solo") == "1"
        target["gain_db"] = min(max(_num(s.get("dblevel")), -60.0), 12.0)
        target["routes"] = _routes(s, BUSES)
        cells = strip_eq.get(vm_index)
        if cells:
            target["eq"] = _eq(cells, s.get("EQon") == "1")
        tone = _tone_eq(s)
        if tone:
            target["eq"] = tone
        target["effects"] = _strip_effects(s, comps.get(vm_index), gates.get(vm_index), pitches.get(vm_index))
        if device is not None:
            match = match_device(device, device_list)
            target["device"] = match or ""
            if match is None:
                result.unmatched.append(device)

    for key, vm_index in zip(HW_INPUTS, hw_sources, strict=False):
        dev = device_name(in_devs, vm_index)
        fill(cfg["inputs"][key], vm_index, labels.get(f"LabelStrip{vm_index}") or dev, dev, sources)
        notes.append(tr("{source} → {target}", source=cfg["inputs"][key]["name"], target=key))
    for vm_index in hw_sources[len(HW_INPUTS):]:
        notes.append(tr("Skipped {name}: TuxMeeter has only {n} hardware inputs.",
                        name=labels.get(f"LabelStrip{vm_index}") or device_name(in_devs, vm_index), n=len(HW_INPUTS)))

    for key, (kind, vm_index, virtual_no) in zip(VIRT_INPUTS, virtual_sources, strict=False):
        if kind == "virtual":
            label = labels.get(f"LabelVirtualStrip{virtual_no}") or ""
        else:
            label = labels.get(f"LabelStrip{vm_index}") or ""
        fill(cfg["inputs"][key], vm_index, label)
        app = _app_key(label) if kind == "app" else None
        if app:
            cfg["inputs"][key]["apps"] = [app]
            notes.append(tr("{source} → {target}, app “{app}” assigned", source=label, target=key, app=app))
        else:
            notes.append(tr("{source} → {target}", source=label or key, target=key))
    for kind, vm_index, virtual_no in virtual_sources[len(VIRT_INPUTS):]:
        label = labels.get(f"LabelVirtualStrip{virtual_no}" if kind == "virtual" else f"LabelStrip{vm_index}")
        notes.append(tr("Skipped {name}: TuxMeeter has only {n} virtual inputs.", name=label or vm_index,
                        n=len(VIRT_INPUTS)))

    for i, key in enumerate(HW_BUSES[:n_a], 1):
        b = buses.get(i, {})
        target = cfg["buses"][key]
        dev = device_name(out_devs, i)
        target["name"] = labels.get(f"LabelBus{i}") or dev
        target["mute"] = b.get("mute") == "1"
        target["gain_db"] = min(max(_num(b.get("dblevel")), -60.0), 12.0)
        if bus_eq.get(i):
            target["eq"] = _eq(bus_eq[i], b.get("EQon") == "1")
        if b.get("mono") == "1":
            target["effects"] = normalize_effects([{"type": "stereo_tools", "params": {"mono": True}}])
        if dev:
            match = match_device(dev, sinks)
            target["device"] = match or ""
            if match is None:
                result.unmatched.append(dev)
    monitor_bus = next((key for i, key in enumerate(HW_BUSES[:n_a], 1) if buses.get(i, {}).get("monitor") == "1"),
                       None)
    if monitor_bus:
        cfg["monitor"]["bus"] = monitor_bus
    for i, key in enumerate(VIRT_BUSES[:n_b], 1):
        vm_index = n_a + i
        b = buses.get(vm_index, {})
        target = cfg["buses"][key]
        target["name"] = labels.get(f"LabelVirtualBus{i}") or ""
        target["mute"] = b.get("mute") == "1"
        target["gain_db"] = min(max(_num(b.get("dblevel")), -60.0), 12.0)
        if bus_eq.get(vm_index):
            target["eq"] = _eq(bus_eq[vm_index], b.get("EQon") == "1")
        if b.get("mono") == "1":
            target["effects"] = normalize_effects([{"type": "stereo_tools", "params": {"mono": True}}])
    hidden = list(HW_INPUTS[len(hw_sources):]) + list(VIRT_INPUTS[len(virtual_sources):])
    for i, key in enumerate(HW_BUSES, 1):
        if i > n_a or not (device_name(out_devs, i) or labels.get(f"LabelBus{i}")):
            hidden.append(key)
    for i, key in enumerate(VIRT_BUSES, 1):
        b = buses.get(n_a + i, {})
        if i > n_b or (not labels.get(f"LabelVirtualBus{i}") and b.get("mute") == "1"):
            hidden.append(key)
    for key in hidden:
        (cfg["inputs"] if key in cfg["inputs"] else cfg["buses"])[key]["enabled"] = False
    if hidden:
        notes.append(tr("Unused channels are hidden: {keys}. Show them under Audio → Channels …",
                        keys=", ".join(hidden)))
    if n_a > len(HW_BUSES) or n_b > len(VIRT_BUSES):
        notes.append(tr("Voicemeeter has more outputs than TuxMeeter; the extra ones were skipped."))

    sends = any(_num(s.get(k)) > 0 for s in strips.values() for k in ("sendR", "sendD", "sendFx1", "sendFx2"))
    if sends:
        notes.append(tr("Reverb/delay sends are not imported. Add a Reverb or Delay effect to the channel instead."))
    if any(i.get("status") == "1" for i in _elements(raw, "VBANStreamIn") + _elements(raw, "VBANStreamOut")):
        notes.append(tr("VBAN streams are not supported and were skipped."))
    return result
