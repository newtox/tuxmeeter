import jack
import numpy as np

from .constants import APP_NAME, BUSES, INPUTS, PORT_TAG
from .mixer import Mixer


class Engine(Mixer):
    def __init__(self, cfg):
        """Connects to PipeWire through JACK and registers a left and right port per input and bus."""
        self.xruns = 0
        self.closing = False
        self.client = jack.Client(APP_NAME, no_start_server=True)
        super().__init__(cfg, self.client.samplerate)
        self.in_ports = {k: (self.client.inports.register(f"{PORT_TAG}in_{k}_L"),
                             self.client.inports.register(f"{PORT_TAG}in_{k}_R")) for k in INPUTS}
        self.out_ports = {k: (self.client.outports.register(f"{PORT_TAG}out_{k}_L"),
                              self.client.outports.register(f"{PORT_TAG}out_{k}_R")) for k in BUSES}
        self.client.set_process_callback(self.process)
        self.client.set_xrun_callback(self.on_xrun)
        self.client.activate()

    def on_xrun(self, _delay):
        self.xruns += 1

    def process(self, frames):
        """The JACK callback: reads all inputs, mixes them and writes the buses.
        Any error outputs silence instead of crashing the audio thread.
        """
        if self.closing:
            return
        try:
            blocks = {k: np.array((left.get_array(), right.get_array()), dtype=np.float64)
                      for k, (left, right) in self.in_ports.items()}
            outputs = self.run(blocks, frames)
            for key, (left, right) in self.out_ports.items():
                y = outputs.get(key)
                if y is None:
                    left.get_array().fill(0)
                    right.get_array().fill(0)
                else:
                    left.get_array()[:] = y[0]
                    right.get_array()[:] = y[1]
        except Exception:
            for left, right in self.out_ports.values():
                left.get_array().fill(0)
                right.get_array().fill(0)

    def close(self):
        self.closing = True
        try:
            self.client.deactivate()
            self.client.close()
        except Exception:
            pass
