import math
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, resample_poly

from ..i18n import tr
from .base import Effect, db_to_lin, file, num, register

SPACE = tr("Time & space")


@register
class Delay(Effect):
    kind = "delay"
    name = tr("Delay")
    category = SPACE
    params = (
        num("time_l", tr("Time left"), 1, 2000, 250, "ms", 0),
        num("time_r", tr("Time right"), 1, 2000, 250, "ms", 0),
        num("feedback", tr("Feedback"), 0, 95, 30, "%", 0),
        num("wet", tr("Wet"), 0, 100, 35, "%", 0),
        num("dry", tr("Dry"), 0, 100, 100, "%", 0),
    )

    def reset(self):
        self.size = int(2.1 * self.fs)
        self.buf = np.zeros((2, self.size))
        self.pos = [0, 0]

    def process(self, x):
        """Delays each side separately and feeds the echo back into the delay line.
        Works in chunks of at most the delay length, so feedback from inside the same block is used.
        """
        p = self.p
        n = x.shape[-1]
        fb = p["feedback"] / 100
        out = np.empty_like(x)
        for c, key in enumerate(("time_l", "time_r")):
            d = max(1, min(int(p[key] * 1e-3 * self.fs), self.size - 1))
            buf = self.buf[c]
            i = 0
            while i < n:
                m = min(d, n - i)
                idx = (self.pos[c] + np.arange(m)) % self.size
                read = buf[(idx - d) % self.size]
                buf[idx] = x[c, i:i + m] + fb * read
                out[c, i:i + m] = read
                self.pos[c] = (self.pos[c] + m) % self.size
                i += m
        return x * (p["dry"] / 100) + out * (p["wet"] / 100)


class _Comb:
    def __init__(self, size):
        self.buf = np.zeros(size)
        self.size = size
        self.pos = 0
        self.store = 0.0

    def run(self, inp, feedback, damp):
        """Feeds the input through the comb filter with damped feedback (Freeverb style) and returns its output."""
        m = inp.shape[0]
        idx = (self.pos + np.arange(m)) % self.size
        out = self.buf[idx]
        filt, zf = lfilter([1 - damp], [1, -damp], out, zi=[damp * self.store])
        self.store = filt[-1] if m else self.store
        self.buf[idx] = inp + filt * feedback
        self.pos = (self.pos + m) % self.size
        return out


class _Allpass:
    def __init__(self, size):
        self.buf = np.zeros(size)
        self.size = size
        self.pos = 0

    def run(self, inp):
        """Feeds the input through the allpass filter, which diffuses the echoes, and returns its output."""
        m = inp.shape[0]
        idx = (self.pos + np.arange(m)) % self.size
        bufout = self.buf[idx]
        self.buf[idx] = inp + bufout * 0.5
        self.pos = (self.pos + m) % self.size
        return bufout - inp


COMBS = (1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617)
ALLPASSES = (556, 441, 341, 225)
SPREAD = 23


@register
class Reverb(Effect):
    kind = "reverb"
    name = tr("Reverb")
    category = SPACE
    params = (
        num("room", tr("Room size"), 0, 100, 60, "%", 0),
        num("damping", tr("Damping"), 0, 100, 50, "%", 0),
        num("width", tr("Stereo width"), 0, 100, 100, "%", 0),
        num("wet", tr("Wet"), 0, 100, 25, "%", 0),
        num("dry", tr("Dry"), 0, 100, 100, "%", 0),
    )

    def reset(self):
        """Creates the comb and allpass filters for both sides. The right side is slightly longer for stereo width.
        Blocks are processed in chunks no longer than the shortest allpass, so its feedback stays correct.
        """
        scale = self.fs / 44100
        self.combs = [[_Comb(int((c + s) * scale)) for c in COMBS] for s in (0, SPREAD)]
        self.allpasses = [[_Allpass(int((a + s) * scale)) for a in ALLPASSES] for s in (0, SPREAD)]
        self.chunk = min(a.size for side in self.allpasses for a in side)

    def process(self, x):
        """A Freeverb reverb: eight comb filters in parallel, then four allpasses in series, per side."""
        p = self.p
        n = x.shape[-1]
        feedback = p["room"] / 100 * 0.28 + 0.7
        damp = p["damping"] / 100 * 0.4
        inp = (x[0] + x[1]) * 0.015
        wet = np.empty_like(x)
        for c in range(2):
            out = np.empty(n)
            for i in range(0, n, self.chunk):
                seg = inp[i:i + self.chunk]
                acc = sum(comb.run(seg, feedback, damp) for comb in self.combs[c])
                for ap in self.allpasses[c]:
                    acc = ap.run(acc)
                out[i:i + self.chunk] = acc
            wet[c] = out
        w = p["width"] / 100
        level = p["wet"] / 100 * 3
        wet1, wet2 = level * (w / 2 + 0.5), level * ((1 - w) / 2)
        left = wet[0] * wet1 + wet[1] * wet2
        right = wet[1] * wet1 + wet[0] * wet2
        return x * (p["dry"] / 100) + np.array((left, right))


@register
class Pitch(Effect):
    kind = "pitch"
    name = tr("Pitch")
    category = SPACE
    params = (
        num("semitones", tr("Semitones"), -12, 12, 0, "st", 1),
        num("cents", tr("Cents"), -100, 100, 0, "ct", 0),
        num("window", tr("Window"), 20, 120, 50, "ms", 0),
        num("mix", tr("Mix"), 0, 100, 100, "%", 0),
    )

    SIZE = 1 << 16

    def reset(self):
        self.buf = np.zeros((2, self.SIZE))
        self.write = 0
        self.phase = 0.0

    def process(self, x):
        """Shifts the pitch with two delay taps that move at the changed speed and fade into each other,
        so the length of the audio stays the same.
        """
        p = self.p
        n = x.shape[-1]
        if not n:
            return x
        idx = (self.write + np.arange(n)) % self.SIZE
        self.buf[:, idx] = x
        ratio = 2 ** ((p["semitones"] + p["cents"] / 100) / 12)
        if abs(ratio - 1) < 1e-6:
            self.write = (self.write + n) % self.SIZE
            return x
        window = p["window"] * 1e-3 * self.fs
        phase = (self.phase + np.arange(1, n + 1) * (1 - ratio) / window) % 1.0
        self.phase = float(phase[-1])
        t = self.write + np.arange(n)
        out = np.zeros_like(x)
        for offset in (0.0, 0.5):
            ph = (phase + offset) % 1.0
            pos = t - (ph * window + 1)
            base = np.floor(pos)
            frac = pos - base
            i0 = base.astype(np.int64) % self.SIZE
            i1 = (i0 + 1) % self.SIZE
            tap = self.buf[:, i0] * (1 - frac) + self.buf[:, i1] * frac
            out += tap * np.sin(np.pi * ph) ** 2
        self.write = (self.write + n) % self.SIZE
        mix = p["mix"] / 100
        return (1 - mix) * x + mix * out


MAX_IR_SECONDS = 6


def load_impulse(path, fs):
    """Loads a WAV impulse response, resampled to the sample rate and cut to a few seconds.
    It's scaled to a fixed energy, so different files sound about equally loud.

    Raises:
        ValueError: If the file is silent.
    """
    rate, data = wavfile.read(path)
    data = np.asarray(data)
    if data.dtype.kind == "i":
        data = data / float(np.iinfo(data.dtype).max)
    elif data.dtype.kind == "u":
        data = (data - 128) / 128.0
    data = data.astype(np.float64)
    data = data[:, None] if data.ndim == 1 else data
    data = data[:, :2].T
    if rate != fs:
        g = math.gcd(int(fs), int(rate))
        data = resample_poly(data, int(fs) // g, int(rate) // g, axis=-1)
    data = data[:, : int(MAX_IR_SECONDS * fs)]
    energy = math.sqrt(float(np.sum(data * data)) / data.shape[0])
    if energy <= 0:
        raise ValueError("silent impulse response")
    return data / energy


@register
class Convolver(Effect):
    kind = "convolver"
    name = tr("Convolver")
    category = SPACE
    params = (
        file("ir", tr("Impulse response (WAV)")),
        num("wet", tr("Wet"), 0, 100, 100, "%", 0),
        num("dry", tr("Dry"), 0, 100, 0, "%", 0),
        num("gain", tr("Output"), -24, 24, 0, "dB"),
    )

    def reset(self):
        self.ir = None
        self.loaded = None
        self.block = 0
        self.error = ""

    def update(self):
        """Loads the impulse response when its path changes. Errors are kept in self.error for the UI."""
        path = self.p["ir"]
        if path == self.loaded:
            return
        self.loaded = path
        self.block = 0
        self.error = ""
        if not path:
            self.ir = None
            return
        try:
            self.ir = load_impulse(Path(path).expanduser(), self.fs)
        except (OSError, ValueError) as e:
            self.ir = None
            self.error = str(e)

    def prepare(self, n):
        """Splits the impulse response into parts of the block size and precomputes their spectra."""
        ir = self.ir
        parts = math.ceil(ir.shape[1] / n)
        padded = np.zeros((ir.shape[0], parts * n))
        padded[:, : ir.shape[1]] = ir
        self.spectra = np.fft.rfft(padded.reshape(ir.shape[0], parts, n), 2 * n, axis=-1).transpose(1, 0, 2)
        self.fdl = np.zeros((parts, 2, n + 1), dtype=complex)
        self.head = 0
        self.prev = np.zeros((2, n))
        self.block = n

    def process(self, x):
        """Convolves the block with the impulse response, using partitioned FFT convolution
        so long responses don't need one huge FFT per block.
        """
        n = x.shape[-1]
        if self.ir is None or not n:
            return x
        if n != self.block:
            self.prepare(n)
        p = self.p
        self.fdl[self.head] = np.fft.rfft(np.concatenate([self.prev, x], axis=1), axis=-1)
        self.prev = x.copy()
        order = (self.head - np.arange(self.fdl.shape[0])) % self.fdl.shape[0]
        spectrum = np.sum(self.fdl[order] * self.spectra, axis=0)
        self.head = (self.head + 1) % self.fdl.shape[0]
        wet = np.fft.irfft(spectrum, 2 * n, axis=-1)[:, n:]
        return (x * (p["dry"] / 100) + wet * (p["wet"] / 100)) * db_to_lin(p["gain"])
