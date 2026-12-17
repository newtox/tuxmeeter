import json
import re
import subprocess
import threading
from pathlib import Path

from .config import is_enabled
from .constants import APP_NAME, BUSES, INPUTS, NODE_PREFIX, PORT_TAG, VIRT_BUSES, VIRT_INPUTS, virt_desc, virt_node
from .i18n import tr


def run(cmd):
    """Runs a command and returns its output. Raises RuntimeError with the error output if it fails."""
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or tr("{program} failed", program=cmd[0]))
    return r.stdout


def try_run(cmd):
    """Runs a command and returns whether it succeeded, without raising."""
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
        """Creates the virtual device as a null sink, unless it already exists.
        Inputs become a sink apps can play to, buses a source apps can record from.
        """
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
        """Removes the virtual device, if it was loaded."""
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
        """Creates all enabled virtual devices after removing old ones,
        then sets the default devices the user chose or puts back the previous ones.
        """
        self.purge()

        def load_enabled():
            for key in VIRT_INPUTS + VIRT_BUSES:
                if is_enabled(cfg, key):
                    self.load(key)

        before = {kind: get_default(kind) for kind in ("sink", "source")}
        load_enabled()
        self.restore_defaults(cfg, before)

    def restore_defaults(self, cfg, before):
        """Sets the default playback and recording device to the virtual device chosen in the config.
        If none is chosen, the defaults from before are put back, unless they were TuxMeeter's own.
        """
        for kind in ("sink", "source"):
            wanted = cfg.get("defaults", {}).get(kind)
            if wanted in self.modules:
                try_run(["pactl", f"set-default-{kind}", virt_node(wanted)])
            elif before[kind] and not before[kind].startswith(NODE_PREFIX):
                try_run(["pactl", f"set-default-{kind}", before[kind]])

    def set_enabled(self, key, on):
        """Creates or removes a virtual device while keeping the user's default devices."""
        self.keep_defaults(lambda: self.load(key) if on else self.unload(key))

    def teardown(self):
        """Removes all virtual devices, in the reverse order they were created."""
        for key in reversed(list(self.modules)):
            self.unload(key)


def get_default(kind):
    """The name of the default sink or source, or an empty string if pactl fails."""
    try:
        return run(["pactl", f"get-default-{kind}"]).strip()
    except RuntimeError:
        return ""


def list_nodes():
    """The audio devices from pw-dump that can be chosen as input or output, sorted by name.
    TuxMeeter's own devices are left out.

    Returns:
        Two lists of (node name, description): sources and sinks.
    """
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
    """Strips the ALSA plug-in [...] wrapper from a name and turns placeholder names into an empty string."""
    value = str(value or "").strip()
    match = ALSA_PLUGIN.match(value)
    if match:
        value = match.group(1).strip()
    return "" if value.casefold() in PLACEHOLDER_NAMES else value


def process_name(pid):
    """The program name from the process' command line, preferring a Windows .exe for Wine games.
    Wrappers like wine or python are skipped. Empty if the process can't be read.
    """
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
    """Works out which app a stream belongs to, so it can be assigned to a virtual input.

    Args:
        props: The stream's PipeWire properties.
        lookup: Finds the program name for a process ID, replaceable in tests.

    Returns:
        A stable key for the app and a name to show for it.
    """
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
    """Picks the left and right port from a device's ports.
    Mono devices use their one port for both sides.

    Returns:
        The left and right port, or (None, None) if the device has no usable ports.
    """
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
        """Wakes the loop so changes are applied right away instead of at the next poll."""
        self.wake.set()

    def stop(self):
        """Ends the loop."""
        self.stopped.set()
        self.wake.set()

    def run(self):
        """Applies the app routing and the links every 2 seconds, or earlier after poke().
        Errors are kept in self.error for the UI instead of stopping the thread.
        """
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
        """All output (-o) or input (-i) ports from pw-link."""
        return [line.strip() for line in run(["pw-link", flag]).splitlines() if line.strip()]

    @staticmethod
    def current_links():
        """The existing links between ports, as (output, input) pairs from pw-link -l."""
        links, current = set(), None
        for line in run(["pw-link", "-l"]).splitlines():
            stripped = line.strip()
            if not line.startswith((" ", "\t")):
                current = stripped
            elif stripped.startswith("|->") and current:
                links.add((current, stripped[3:].strip()))
        return links

    def desired(self):
        """The links TuxMeeter needs: from each enabled input's device to the mixer,
        and from the mixer's bus outputs to each enabled bus device.

        Returns:
            A set of (output port, input port) pairs.
        """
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
        """The apps currently playing audio, with the sink each one plays to.
        TuxMeeter's own streams are left out.

        Returns:
            A list of (stream index, app key, app name, sink name).
        """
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
        """Moves the streams of apps assigned to a virtual input there.
        Apps whose assignment was just removed are moved back to the default output.
        """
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
        """Creates the missing links and removes the ones TuxMeeter no longer needs."""
        want = self.desired()
        have = self.current_links()
        for out_port, in_port in want - have:
            if try_run(["pw-link", out_port, in_port]):
                self.made.add((out_port, in_port))
        # Only links TuxMeeter created itself are removed, never links the user made by hand.
        for out_port, in_port in (self.made & have) - want:
            try_run(["pw-link", "-d", out_port, in_port])
        self.made &= want
