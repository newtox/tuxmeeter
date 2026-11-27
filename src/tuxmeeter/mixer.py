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
        self.inputs[key].routes = tuple(BUSES.index(b) for b in self.cfg["inputs"][key]["routes"] if b in BUSES)

    def run(self, blocks, frames):
        acc = np.zeros((len(BUSES), 2, frames))
        monitor = None
        for key in INPUTS:
            ch = self.inputs[key]
            if not ch.cfg.get("enabled", True):
                continue
            y = ch.process(blocks[key])
            for b in ch.routes:
                acc[b] += y
            if ch.cfg.get("monitor") and not ch.cfg.get("mute"):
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

    def take_monitor_peak(self):
        p, self.monitor_peak = self.monitor_peak, [0.0, 0.0]
        return p
