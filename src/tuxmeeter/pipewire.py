import json
import re
import subprocess
import threading
from pathlib import Path

from .config import is_enabled
from .constants import APP_NAME, BUSES, INPUTS, NODE_PREFIX, PORT_TAG, VIRT_BUSES, VIRT_INPUTS, virt_desc, virt_node
from .i18n import tr


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or tr("{program} failed", program=cmd[0]))
    return r.stdout


def try_run(cmd):
    try:
        run(cmd)
        return True
    except RuntimeError:
        return False

class VirtualDevices:
    def __init__(self):
        self.modules = {}

    # Removes TuxMeeter modules left over from a crash or a previous run before new ones are loaded.
    def purge(self):
        for line in run(["pactl", "list", "short", "modules"]).splitlines():
            cols = line.split("\t")
            if len(cols) > 2 and NODE_PREFIX in cols[2]:
                try_run(["pactl", "unload-module", cols[0]])

    def load(self, key):
        if key in self.modules:
            return
        args = ["module-null-sink"]
        if key in VIRT_BUSES:
            # Buses are exposed as a virtual source so other apps list them as a microphone.
            args.append("media.class=Audio/Source/Virtual")
        args += [f"sink_name={virt_node(key)}", "channel_map=front-left,front-right",
                 f"sink_properties=device.description={virt_desc(key)}"]
        self.modules[key] = run(["pactl", "load-module", *args]).strip()

    def unload(self, key):
        mid = self.modules.pop(key, None)
        if mid:
            try_run(["pactl", "unload-module", mid])

    # Loading or unloading a null sink can make PipeWire switch the default device,
    # so the user's previous default is put back afterwards.
    def keep_defaults(self, action):
        defaults = {kind: get_default(kind) for kind in ("sink", "source")}
        action()
        for kind, name in defaults.items():
            if name and not name.startswith(NODE_PREFIX):
                try_run(["pactl", f"set-default-{kind}", name])

    def create(self, cfg):
        self.purge()

        def load_enabled():
            for key in VIRT_INPUTS + VIRT_BUSES:
                if is_enabled(cfg, key):
                    self.load(key)

        before = {kind: get_default(kind) for kind in ("sink", "source")}
        load_enabled()
        self.restore_defaults(cfg, before)

    def restore_defaults(self, cfg, before):
        for kind in ("sink", "source"):
            wanted = cfg.get("defaults", {}).get(kind)
            if wanted in self.modules:
                try_run(["pactl", f"set-default-{kind}", virt_node(wanted)])
            elif before[kind] and not before[kind].startswith(NODE_PREFIX):
                try_run(["pactl", f"set-default-{kind}", before[kind]])

    def set_enabled(self, key, on):
        self.keep_defaults(lambda: self.load(key) if on else self.unload(key))

    def teardown(self):
        for key in reversed(list(self.modules)):
            self.unload(key)


def get_default(kind):
    try:
        return run(["pactl", f"get-default-{kind}"]).strip()
    except RuntimeError:
        return ""


def list_nodes():
    data = json.loads(run(["pw-dump"]) or "[]")
    sources, sinks = [], []
    for obj in data:
        if obj.get("type") != "PipeWire:Interface:Node":
            continue
        props = (obj.get("info") or {}).get("props") or {}
        name = props.get("node.name", "")
        cls = props.get("media.class", "")
        if not name or name.startswith(NODE_PREFIX):
            continue
        desc = props.get("node.description") or props.get("node.nick") or name
        if cls in ("Audio/Source", "Audio/Source/Virtual", "Audio/Duplex"):
            sources.append((name, desc))
        if cls in ("Audio/Sink", "Audio/Duplex"):
            sinks.append((name, desc))
    def by_label(d):
        return d[1].casefold()
    return sorted(sources, key=by_label), sorted(sinks, key=by_label)


# Wine/Proton games and some runtimes report a wrapper (wine64-preloader, python, ...) or a
# generic name instead of the game, so the real name is taken from /proc/<pid>/cmdline.
PLACEHOLDER_NAMES = {"", "null", "(null)", "none", "unknown", "default", "audio stream", "playback",
                     "sdl application", "openal soft", "alsa plug-in"}
WRAPPERS = {"wine", "wine64", "wine-preloader", "wine64-preloader", "wineserver", "wine64-preloader.exe",
            "python", "python3", "java", "sh", "bash", "pressure-vessel-adverb", "steam-runtime-launcher-service"}
ALSA_PLUGIN = re.compile(r"^ALSA plug-in \[(.+)\]$")


def _clean(value):
    value = str(value or "").strip()
    match = ALSA_PLUGIN.match(value)
    if match:
        value = match.group(1).strip()
    return "" if value.casefold() in PLACEHOLDER_NAMES else value


def process_name(pid):
    try:
        args = Path(f"/proc/{int(pid)}/cmdline").read_bytes().split(b"\0")
    except (OSError, TypeError, ValueError):
        return ""
    parts = [a.decode(errors="ignore").strip() for a in args if a.strip()]
    for part in parts:
        base = re.split(r"[\\/]", part)[-1]
        if base.lower().endswith(".exe") and base.casefold() not in WRAPPERS:
            return base[:-4]
    for part in parts:
        base = re.split(r"[\\/]", part)[-1]
        if base and base.casefold() not in WRAPPERS and not base.startswith("-"):
            return base
    return ""


def identify_app(props, lookup=process_name):
    binary = _clean(props.get("application.process.binary"))
    name = _clean(props.get("application.name"))
    exe = ""
    if not binary or binary.casefold() in WRAPPERS or not name:
        exe = _clean(lookup(props.get("application.process.id")))
    if binary.casefold() in WRAPPERS:
        binary = ""
    key = binary or exe or name or _clean(props.get("application.id")) or _clean(props.get("node.name")) \
        or _clean(props.get("media.name"))
    return key, name or exe or key


def split_lr(ports):
    def find(tags):
        for p in ports:
            short = p.rpartition(":")[2].upper()
            if any(short.endswith(t) for t in tags):
                return p
        return None
    left, right = find(("_FL", "_L", "_1", "LEFT")), find(("_FR", "_R", "_2", "RIGHT"))
    if left and right:
        return left, right
    if len(ports) == 1:
        return ports[0], ports[0]
    mono = find(("MONO",))
    if mono:
        return mono, mono
    if len(ports) >= 2:
        first, second = sorted(ports)[:2]
        return first, second
    return None, None


class Linker(threading.Thread):
    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.wake = threading.Event()
        self.stopped = threading.Event()
        self.made = set()
        self.error = ""
        self.running_apps = {}
        self.released = set()
        self.defaults = {"sink": "", "source": ""}

    def poke(self):
        self.wake.set()

    def stop(self):
        self.stopped.set()
        self.wake.set()

    def run(self):
        while not self.stopped.is_set():
            self.defaults = {kind: get_default(kind) for kind in ("sink", "source")}
            try:
                self.apply_apps()
                self.reconcile()
                self.error = ""
            except Exception as e:
                self.error = str(e)
            # pw-link has no change events, so the graph is polled; poke() wakes the loop early.
            self.wake.wait(2.0)
            self.wake.clear()

    @staticmethod
    def ports(flag):
        return [line.strip() for line in run(["pw-link", flag]).splitlines() if line.strip()]

    @staticmethod
    def current_links():
        links, current = set(), None
        for line in run(["pw-link", "-l"]).splitlines():
            stripped = line.strip()
            if not line.startswith((" ", "\t")):
                current = stripped
            elif stripped.startswith("|->") and current:
                links.add((current, stripped[3:].strip()))
        return links

    def desired(self):
        outs, ins = self.ports("-o"), self.ports("-i")
        own_in = {p.rpartition(":")[2]: p for p in ins if p.rpartition(":")[2].startswith(PORT_TAG)}
        own_out = {p.rpartition(":")[2]: p for p in outs if p.rpartition(":")[2].startswith(PORT_TAG)}

        def of_node(ports, node):
            return [p for p in ports if p.rpartition(":")[0] == node]
        pairs = set()
        for key in INPUTS:
            if not is_enabled(self.cfg, key):
                continue
            dst_l, dst_r = own_in.get(f"{PORT_TAG}in_{key}_L"), own_in.get(f"{PORT_TAG}in_{key}_R")
            if key in VIRT_INPUTS:
                src = [p for p in of_node(outs, virt_node(key)) if "monitor" in p.rpartition(":")[2]]
            else:
                node = self.cfg["inputs"][key]["device"]
                src = of_node(outs, node) if node else []
            src_l, src_r = split_lr(src)
            if src_l and dst_l and dst_r:
                pairs.update({(src_l, dst_l), (src_r, dst_r)})
        for key in BUSES:
            if not is_enabled(self.cfg, key):
                continue
            src_l, src_r = own_out.get(f"{PORT_TAG}out_{key}_L"), own_out.get(f"{PORT_TAG}out_{key}_R")
            node = virt_node(key) if key in VIRT_BUSES else self.cfg["buses"][key]["device"]
            dst_l, dst_r = split_lr(of_node(ins, node) if node else [])
            if dst_l and src_l and src_r:
                pairs.update({(src_l, dst_l), (src_r, dst_r)})
        return pairs

    @staticmethod
    def app_streams():
        sinks = {}
        for line in run(["pactl", "list", "short", "sinks"]).splitlines():
            cols = line.split("\t")
            if len(cols) > 1:
                sinks[cols[0]] = cols[1]
        streams = []
        for s in json.loads(run(["pactl", "-f", "json", "list", "sink-inputs"]) or "[]"):
            props = s.get("properties") or {}
            key, name = identify_app(props)
            if not key or APP_NAME in (key, name) or "index" not in s:
                continue
            streams.append((str(s["index"]), key, name, sinks.get(str(s.get("sink")), "")))
        return streams

    def apply_apps(self):
        owner = {app: virt_node(k) for k in VIRT_INPUTS if is_enabled(self.cfg, k)
                 for app in self.cfg["inputs"][k].get("apps", [])}
        released, self.released = self.released, set()
        streams = self.app_streams()
        self.running_apps = {key: name for _, key, name, _ in streams}
        fallback = None
        for index, key, _, sink in streams:
            target = owner.get(key)
            if target and sink != target:
                try_run(["pactl", "move-sink-input", index, target])
            elif not target and key in released and sink.startswith(NODE_PREFIX):
                if fallback is None:
                    fallback = get_default("sink")
                    if fallback.startswith(NODE_PREFIX):
                        fallback = ""
                if fallback:
                    try_run(["pactl", "move-sink-input", index, fallback])

    def reconcile(self):
        want = self.desired()
        have = self.current_links()
        for out_port, in_port in want - have:
            if try_run(["pw-link", out_port, in_port]):
                self.made.add((out_port, in_port))
        # Only links TuxMeeter created itself are removed, never links the user made by hand.
        for out_port, in_port in (self.made & have) - want:
            try_run(["pw-link", "-d", out_port, in_port])
        self.made &= want
