import numpy as np

from ..i18n import tr
from .base import Effect, num, register

FRAME = 512
HOP = 128
NOISE_BIAS = 5.0


@register
class NoiseReduction(Effect):
    kind = "noise_reduction"
    name = tr("Noise reduction")
    category = tr("Voice")
    params = (
        num("reduction", tr("Reduction"), 0, 40, 18, "dB"),
        num("sensitivity", tr("Sensitivity"), 0, 20, 6, "dB"),
        num("adapt", tr("Noise adaptation"), 1, 30, 4, "dB/s"),
    )

    def reset(self):
        self.window = np.sqrt(np.hanning(FRAME + 1)[:FRAME])
        bins = FRAME // 2 + 1
        self.frame = np.zeros((2, FRAME))
        self.ola = np.zeros((2, FRAME))
        self.fifo_in = np.zeros((2, 0))
        self.fifo_out = np.zeros((2, FRAME))
        self.smooth = np.zeros((2, bins))
        self.noise = np.full((2, bins), 1e-6)
        self.gain = np.ones((2, bins))
        self.frames_seen = 0

    def hop(self, chunk):
        """Processes one hop with spectral subtraction. The noise estimate follows the quietest level
        per frequency and slowly rises, so it adapts to changing noise.
        Frequencies close to the noise are turned down, at most by the reduction.
        """
        p = self.p
        self.frame = np.concatenate([self.frame[:, HOP:], chunk], axis=1)
        spec = np.fft.rfft(self.frame * self.window, axis=-1)
        power = spec.real ** 2 + spec.imag ** 2
        self.smooth = 0.6 * self.smooth + 0.4 * power
        rise = 10 ** (p["adapt"] / 10 / (self.fs / HOP))
        if self.frames_seen == 0:
            self.noise = np.maximum(self.smooth, 1e-12)
        else:
            self.noise = np.minimum(self.noise * rise, np.maximum(self.smooth, 1e-12))
        self.frames_seen += 1
        floor = 10 ** (-p["reduction"] / 20)
        threshold = self.noise * NOISE_BIAS * 10 ** (p["sensitivity"] / 10)
        target = np.clip(1 - threshold / np.maximum(power, 1e-20), floor, 1.0)
        self.gain = np.maximum(target, 0.5 * self.gain + 0.5 * target)
        out = np.fft.irfft(spec * self.gain, FRAME, axis=-1) * self.window * 0.5
        self.ola += out
        result = self.ola[:, :HOP].copy()
        self.ola = np.concatenate([self.ola[:, HOP:], np.zeros((2, HOP))], axis=1)
        return result

    def process(self, x):
        """Collects the audio into hops for the FFT and returns as much as came in.
        This adds one frame of latency.
        """
        n = x.shape[-1]
        self.fifo_in = np.concatenate([self.fifo_in, x], axis=1)
        produced = []
        while self.fifo_in.shape[1] >= HOP:
            produced.append(self.hop(self.fifo_in[:, :HOP]))
            self.fifo_in = self.fifo_in[:, HOP:]
        if produced:
            self.fifo_out = np.concatenate([self.fifo_out, *produced], axis=1)
        out = self.fifo_out[:, :n]
        self.fifo_out = self.fifo_out[:, n:]
        return out
