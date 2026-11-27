import jack
import numpy as np

from .constants import APP_NAME, BUSES, INPUTS, PORT_TAG
from .dsp import DspChannel


class Engine:
    def __init__(self, cfg):
        self.cfg = cfg
        self.xruns = 0
        self.client = jack.Client(APP_NAME, no_start_server=True)
        self.fs = self.client.samplerate
        self.inputs = {k: DspChannel(cfg["inputs"][k], self.fs) for k in INPUTS}
        self.buses = {k: DspChannel(cfg["buses"][k], self.fs) for k in BUSES}
        self.in_ports = {k: (self.client.inports.register(f"{PORT_TAG}in_{k}_L"),
                             self.client.inports.register(f"{PORT_TAG}in_{k}_R")) for k in INPUTS}
        self.out_ports = {k: (self.client.outports.register(f"{PORT_TAG}out_{k}_L"),
                              self.client.outports.register(f"{PORT_TAG}out_{k}_R")) for k in BUSES}
        for k in INPUTS:
            self.refresh_routes(k)
        self.client.set_process_callback(self.process)
        self.client.set_xrun_callback(self.on_xrun)
        self.client.activate()

    def on_xrun(self, _delay):
        self.xruns += 1

    def refresh_routes(self, key):
        self.inputs[key].routes = tuple(BUSES.index(b) for b in self.cfg["inputs"][key]["routes"] if b in BUSES)

    def process(self, frames):
        try:
            acc = np.zeros((len(BUSES), 2, frames))
            for key in INPUTS:
                left, right = self.in_ports[key]
                ch = self.inputs[key]
                if not ch.cfg.get("enabled", True):
                    continue
                y = ch.process(np.array((left.get_array(), right.get_array()), dtype=np.float64))
                for b in ch.routes:
                    acc[b] += y
            for i, key in enumerate(BUSES):
                left, right = self.out_ports[key]
                if not self.buses[key].cfg.get("enabled", True):
                    left.get_array().fill(0)
                    right.get_array().fill(0)
                    continue
                y = np.clip(self.buses[key].process(acc[i]), -1.0, 1.0)
                left.get_array()[:] = y[0]
                right.get_array()[:] = y[1]
        except Exception:
            for left, right in self.out_ports.values():
                left.get_array().fill(0)
                right.get_array().fill(0)

    def close(self):
        try:
            self.client.deactivate()
            self.client.close()
        except Exception:
            pass
