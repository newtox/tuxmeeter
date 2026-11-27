import math

import numpy as np
from scipy.signal import sosfilt

IDENTITY = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]


def biquad(band, fs):
    kind = band["type"]
    f = min(max(float(band["freq"]), 10.0), fs * 0.45)
    q = max(float(band["q"]), 0.05)
    a = 10 ** (float(band["gain"]) / 40)
    w = 2 * math.pi * f / fs
    cw, sw = math.cos(w), math.sin(w)
    alpha = sw / (2 * q)
    if kind == "peak":
        b0, b1, b2 = 1 + alpha * a, -2 * cw, 1 - alpha * a
        a0, a1, a2 = 1 + alpha / a, -2 * cw, 1 - alpha / a
    elif kind in ("lowshelf", "highshelf"):
        sa = 2 * math.sqrt(a) * alpha
        if kind == "lowshelf":
            b0 = a * ((a + 1) - (a - 1) * cw + sa)
            b1 = 2 * a * ((a - 1) - (a + 1) * cw)
            b2 = a * ((a + 1) - (a - 1) * cw - sa)
            a0 = (a + 1) + (a - 1) * cw + sa
            a1 = -2 * ((a - 1) + (a + 1) * cw)
            a2 = (a + 1) + (a - 1) * cw - sa
        else:
            b0 = a * ((a + 1) + (a - 1) * cw + sa)
            b1 = -2 * a * ((a - 1) + (a + 1) * cw)
            b2 = a * ((a + 1) + (a - 1) * cw - sa)
            a0 = (a + 1) - (a - 1) * cw + sa
            a1 = 2 * ((a - 1) - (a + 1) * cw)
            a2 = (a + 1) - (a - 1) * cw - sa
    elif kind == "highpass":
        b0, b1, b2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2
        a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
    elif kind == "lowpass":
        b0, b1, b2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2
        a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
    else:
        return list(IDENTITY)
    return [b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]


def build_sos(eq, fs, force=False):
    if not (eq["enabled"] or force):
        return None
    return np.array([biquad(b, fs) if b.get("on", True) else IDENTITY for b in eq["bands"]], dtype=np.float64)


def response_db(eq, fs, freqs):
    z = np.exp(-1j * 2 * np.pi * freqs / fs)
    h = np.ones_like(z)
    for b0, b1, b2, _, a1, a2 in build_sos(eq, fs, force=True):
        h *= (b0 + b1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)
    return 20 * np.log10(np.maximum(np.abs(h), 1e-9))


class DspChannel:
    def __init__(self, cfg, fs):
        self.cfg = cfg
        self.fs = fs
        self.peak = [0.0, 0.0]
        self.routes = ()
        self.sos = None
        self.zi = np.zeros((len(cfg["eq"]["bands"]), 2, 2))
        self.gain_target = 0.0
        self.refresh_gain()
        self.gain_cur = self.gain_target
        self.refresh_eq()

    def refresh_gain(self):
        self.gain_target = 0.0 if self.cfg["mute"] else 10 ** (float(self.cfg["gain_db"]) / 20)

    def refresh_eq(self):
        self.sos = build_sos(self.cfg["eq"], self.fs)

    def process(self, x):
        sos = self.sos
        if sos is not None:
            x, self.zi = sosfilt(sos, x, axis=-1, zi=self.zi)
        target = self.gain_target
        if target != self.gain_cur:
            x = x * np.linspace(self.gain_cur, target, x.shape[1])
            self.gain_cur = target
        elif target != 1.0:
            x = x * target
        if x.shape[1]:
            p = np.max(np.abs(x), axis=1)
            self.peak[0] = max(self.peak[0], float(p[0]))
            self.peak[1] = max(self.peak[1], float(p[1]))
        return x

    def take_peak(self):
        p, self.peak = self.peak, [0.0, 0.0]
        return p
