import numpy as np

from .constants import BUSES, INPUTS, VIRT_BUSES
from .dsp import DspChannel, db_to_lin

MONITOR_DEFAULT = {"bus": "A1", "gain_db": -6.0}


class Mixer:
    def __init__(self, cfg, fs):
        self.cfg = cfg
        self.fs = fs
        self.inputs = {k: DspChannel(cfg["inputs"][k], fs) for k in INPUTS}
        self.buses = {k: DspChannel(cfg["buses"][k], fs) for k in BUSES}
        self.monitor_peak = [0.0, 0.0]
        for k in INPUTS:
            self.refresh_routes(k)

    def refresh_routes(self, key):
        """Updates which buses the input sends to, as bus indexes for the audio thread."""
        self.inputs[key].routes = tuple(BUSES.index(b) for b in self.cfg["inputs"][key]["routes"] if b in BUSES)

    def run(self, blocks, frames):
        """Mixes one block: runs each input through its effects, adds it to its buses,
        runs each bus through its effects and adds the monitor signal to the monitor bus.

        Args:
            blocks: The audio of each input, shape (2, frames).
            frames: The block length.

        Returns:
            The audio of each bus, clipped to ±1, or None for hidden buses.
        """
        acc = np.zeros((len(BUSES), 2, frames))
        monitor = None
        solo = self.solo_active()
        for key in INPUTS:
            ch = self.inputs[key]
            if not ch.cfg.get("enabled", True):
                continue
            ch.set_silenced(solo and not ch.cfg.get("solo"))
            y = ch.process(blocks[key])
            for b in ch.routes:
                acc[b] += y
            if ch.cfg.get("monitor") and not ch.cfg.get("mute") and not ch.silenced:
                monitor = ch.pre.copy() if monitor is None else monitor + ch.pre
        outputs = {}
        for i, key in enumerate(BUSES):
            ch = self.buses[key]
            if not ch.cfg.get("enabled", True):
                outputs[key] = None
                continue
            y = ch.process(acc[i])
            outputs[key] = y
            if key in VIRT_BUSES and ch.cfg.get("monitor"):
                monitor = y.copy() if monitor is None else monitor + y
        if monitor is not None:
            settings = self.cfg.get("monitor") or MONITOR_DEFAULT
            target = settings.get("bus", "A1")
            monitor = monitor * db_to_lin(float(settings.get("gain_db", 0.0)))
            if monitor.shape[1]:
                p = np.max(np.abs(monitor), axis=1)
                self.monitor_peak = [max(self.monitor_peak[0], float(p[0])), max(self.monitor_peak[1], float(p[1]))]
            if outputs.get(target) is not None:
                outputs[target] = outputs[target] + monitor
        return {k: None if y is None else np.clip(y, -1.0, 1.0) for k, y in outputs.items()}

    def solo_active(self):
        """Whether any visible input is soloed, which silences all others."""
        return any(ch.cfg.get("solo") and ch.cfg.get("enabled", True) for ch in self.inputs.values())

    def take_monitor_peak(self):
        """Returns the monitor's peak per channel since the last call and resets it."""
        p, self.monitor_peak = self.monitor_peak, [0.0, 0.0]
        return p
