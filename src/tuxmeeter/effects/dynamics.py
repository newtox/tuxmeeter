import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from ..dsp import Filter, biquad
from ..i18n import tr
from .base import (
    Dynamics,
    Effect,
    compressor_gain_db,
    db_to_lin,
    expander_gain_db,
    num,
    register,
)

DYNAMICS = tr("Dynamics")


def attack(default=10.0):
    return num("attack", tr("Attack"), 0.1, 500, default, "ms", 1, log=True)


def release(default=150.0):
    return num("release", tr("Release"), 1, 3000, default, "ms", 0, log=True)


@register
class Compressor(Effect):
    kind = "compressor"
    name = tr("Compressor")
    category = DYNAMICS
    params = (
        num("threshold", tr("Threshold"), -60, 0, -18, "dB"),
        num("ratio", tr("Ratio"), 1, 20, 4, ":1"),
        attack(10),
        release(150),
        num("knee", tr("Knee"), 0, 24, 6, "dB"),
        num("makeup", tr("Makeup gain"), 0, 24, 0, "dB"),
    )

    def reset(self):
        self.dyn = Dynamics(self.fs)

    def process(self, x):
        p = self.p
        level = self.dyn.detect(x, p["attack"], p["release"])
        gr = compressor_gain_db(level, p["threshold"], p["ratio"], p["knee"])
        return self.dyn.apply(x, db_to_lin(gr + p["makeup"]))


@register
class Expander(Effect):
    kind = "expander"
    name = tr("Expander")
    category = DYNAMICS
    params = (
        num("threshold", tr("Threshold"), -80, 0, -40, "dB"),
        num("ratio", tr("Ratio"), 1, 10, 2, ":1"),
        attack(5),
        release(200),
        num("range", tr("Max. reduction"), 0, 80, 24, "dB"),
    )

    def reset(self):
        self.dyn = Dynamics(self.fs)

    def process(self, x):
        p = self.p
        level = self.dyn.detect(x, p["attack"], p["release"])
        gr = expander_gain_db(level, p["threshold"], p["ratio"], p["range"])
        return self.dyn.apply(x, db_to_lin(gr))


@register
class Gate(Effect):
    kind = "gate"
    name = tr("Gate")
    category = DYNAMICS
    params = (
        num("threshold", tr("Threshold"), -80, 0, -45, "dB"),
        num("range", tr("Reduction"), 0, 90, 40, "dB"),
        attack(2),
        num("hold", tr("Hold"), 0, 1000, 100, "ms", 0),
        release(150),
    )

    def reset(self):
        self.dyn = Dynamics(self.fs)
        self.hold_left = 0

    def process(self, x):
        """Opens when the peak level goes above the threshold and stays open for the hold time after it drops.
        When closed, the level is turned down by the reduction instead of muted completely.
        """
        p = self.p
        n = x.shape[-1]
        level = self.dyn.detect(x, 0.5, 20, peak=True)
        if level > p["threshold"]:
            self.hold_left = int(p["hold"] * 1e-3 * self.fs)
            target = 1.0
        elif self.hold_left > 0:
            self.hold_left -= n
            target = 1.0
        else:
            target = db_to_lin(-p["range"])
        return self.dyn.apply(x, self.dyn.smooth_gain(target, p["release"], p["attack"], n))


@register
class Limiter(Effect):
    kind = "limiter"
    name = tr("Limiter")
    category = DYNAMICS
    params = (
        num("input", tr("Input gain"), -24, 24, 0, "dB"),
        num("ceiling", tr("Ceiling"), -24, 0, -1, "dB"),
        num("lookahead", tr("Lookahead"), 1, 20, 5, "ms"),
        release(80),
    )

    def reset(self):
        self.size = 0
        self.gain = 1.0

    def prepare(self, size):
        """Sets up the history buffers for a new lookahead length."""
        self.size = size
        self.x_hist = np.zeros((2, size - 1))
        self.req_hist = np.ones(size - 1)
        self.min_hist = np.ones(size - 1)

    def process(self, x):
        """Keeps the peaks below the ceiling. The signal is delayed by the lookahead,
        so the gain can go down before a peak arrives instead of clipping it.
        The gain drops at once and recovers with the release time.
        """
        p = self.p
        n = x.shape[-1]
        if not n:
            return x
        size = max(1, int(p["lookahead"] * 1e-3 * self.fs))
        if size != self.size:
            self.prepare(size)
        ceiling = db_to_lin(p["ceiling"])
        x = x * db_to_lin(p["input"])
        peak = np.max(np.abs(x), axis=0)
        required = np.minimum(1.0, ceiling / np.maximum(peak, 1e-12))
        req = np.concatenate([self.req_hist, required])
        window_min = sliding_window_view(req, size).min(axis=1)
        mins = np.concatenate([self.min_hist, window_min])
        sums = np.cumsum(np.concatenate([[0.0], mins]))
        smooth = (sums[size:] - sums[:-size]) / size
        if size > 1:
            self.req_hist = req[-(size - 1):]
            self.min_hist = mins[-(size - 1):]
        coef = 1 - np.exp(-1 / (max(p["release"], 1) * 1e-3 * self.fs))
        gain = np.empty(n)
        g = self.gain
        for i, target in enumerate(smooth.tolist()):
            g = target if target < g else g + (target - g) * coef
            gain[i] = g
        self.gain = g
        joined = np.concatenate([self.x_hist, x], axis=1)
        delayed = joined[:, :n]
        if size > 1:
            self.x_hist = joined[:, n:]
        return np.clip(delayed * gain, -ceiling, ceiling)


@register
class Maximizer(Limiter):
    kind = "maximizer"
    name = tr("Maximizer")
    params = (
        num("input", tr("Threshold"), 0, 24, 6, "dB"),
        num("ceiling", tr("Ceiling"), -12, 0, -0.5, "dB"),
        num("lookahead", tr("Lookahead"), 1, 20, 5, "ms"),
        release(40),
    )


@register
class AutoGain(Effect):
    kind = "agc"
    name = tr("Automatic gain control")
    category = DYNAMICS
    params = (
        num("target", tr("Target level"), -40, -6, -20, "dB"),
        num("max_gain", tr("Max. gain"), 0, 30, 12, "dB"),
        num("speed", tr("Speed"), 0.1, 10, 2, "s"),
        num("silence", tr("Silence below"), -90, -30, -55, "dB"),
    )

    def reset(self):
        self.dyn = Dynamics(self.fs)
        self.gain_db = 0.0

    def process(self, x):
        """Slowly moves the volume towards the target level, at most by max_gain in either direction.
        Below the silence level the gain stays where it is, so pauses aren't pulled up.
        """
        p = self.p
        n = x.shape[-1]
        level = self.dyn.detect(x, 50, 300)
        if level > p["silence"]:
            want = min(max(p["target"] - level, -p["max_gain"]), p["max_gain"])
            c = np.exp(-n / (p["speed"] * self.fs))
            self.gain_db = want + (self.gain_db - want) * c
        return self.dyn.apply(x, db_to_lin(self.gain_db))


@register
class Deesser(Effect):
    kind = "deesser"
    name = tr("Deesser")
    category = DYNAMICS
    params = (
        num("freq", tr("Frequency"), 2000, 14000, 6000, "Hz", 0, log=True),
        num("threshold", tr("Threshold"), -60, 0, -30, "dB"),
        num("ratio", tr("Ratio"), 1, 20, 4, ":1"),
        num("range", tr("Max. reduction"), 0, 30, 12, "dB"),
        attack(1),
        release(60),
    )

    def reset(self):
        self.dyn = Dynamics(self.fs)
        self.reduction = 0.0
        self.detector = Filter()
        self.shelf = Filter()

    def update(self):
        f = self.p["freq"]
        hp = biquad({"type": "highpass", "freq": f, "q": 0.707}, self.fs)
        self.detector.set([hp, hp])

    def process(self, x):
        """Measures the sharp s-sounds above the frequency and turns them down with a high shelf,
        only as much and as long as they're too loud.
        """
        p = self.p
        n = x.shape[-1]
        level = self.dyn.detect(self.detector(x), 0.5, 30)
        want = min(-compressor_gain_db(level, p["threshold"], p["ratio"], 0), p["range"])
        c = self.dyn.coef(p["attack"] if want > self.reduction else p["release"], n)
        self.reduction = want + (self.reduction - want) * c
        self.shelf.set([biquad({"type": "highshelf", "freq": p["freq"] * 0.8, "q": 0.6,
                                "gain": -self.reduction}, self.fs)])
        return self.shelf(x)


class BandSplit:
    def __init__(self, fs):
        self.fs = fs
        self.lp1, self.hp1, self.lp2, self.hp2, self.ap_lp, self.ap_hp = (Filter() for _ in range(6))

    def set(self, f1, f2):
        """Sets the two crossover frequencies, swapped if they're in the wrong order.
        Uses Linkwitz-Riley filters, so the bands add up to a flat sum.
        """
        f1, f2 = sorted((f1, f2))

        def lr4(kind, f):
            row = biquad({"type": kind, "freq": f, "q": 0.7071}, self.fs)
            return [row, row]

        self.lp1.set(lr4("lowpass", f1))
        self.hp1.set(lr4("highpass", f1))
        self.lp2.set(lr4("lowpass", f2))
        self.hp2.set(lr4("highpass", f2))
        self.ap_lp.set(lr4("lowpass", f2))
        self.ap_hp.set(lr4("highpass", f2))

    def __call__(self, x):
        """Splits a block into low, mid and high. The low band also runs through an allpass at the upper
        crossover, so its phase matches the other two bands when they're added back together.
        """
        low = self.lp1(x)
        rest = self.hp1(x)
        low = self.ap_lp(low) + self.ap_hp(low)
        return low, self.lp2(rest), self.hp2(rest)


def band_params(prefix, label, threshold, ratio):
    """The threshold and ratio parameters of one band of the multiband compressor."""
    return (
        num(f"{prefix}_threshold", tr("{band} threshold", band=label), -60, 0, threshold, "dB"),
        num(f"{prefix}_ratio", tr("{band} ratio", band=label), 1, 20, ratio, ":1"),
    )


BANDS = (("low", tr("Low")), ("mid", tr("Mid")), ("high", tr("High")))


@register
class MultibandCompressor(Effect):
    kind = "multiband_compressor"
    name = tr("Multiband compressor")
    category = DYNAMICS
    params = (
        num("f1", tr("Crossover low/mid"), 40, 1000, 200, "Hz", 0, log=True),
        num("f2", tr("Crossover mid/high"), 1000, 12000, 3000, "Hz", 0, log=True),
        *band_params("low", BANDS[0][1], -24, 3),
        *band_params("mid", BANDS[1][1], -20, 2.5),
        *band_params("high", BANDS[2][1], -22, 3),
        attack(10),
        release(150),
        num("makeup", tr("Makeup gain"), 0, 24, 0, "dB"),
    )

    def reset(self):
        self.split = BandSplit(self.fs)
        self.dyn = [Dynamics(self.fs) for _ in BANDS]

    def update(self):
        self.split.set(self.p["f1"], self.p["f2"])

    def process(self, x):
        p = self.p
        out = 0.0
        for (key, _), band, dyn in zip(BANDS, self.split(x), self.dyn, strict=True):
            level = dyn.detect(band, p["attack"], p["release"])
            gr = compressor_gain_db(level, p[f"{key}_threshold"], p[f"{key}_ratio"], 6)
            out = out + dyn.apply(band, db_to_lin(gr))
        return out * db_to_lin(p["makeup"])


@register
class MultibandGate(Effect):
    kind = "multiband_gate"
    name = tr("Multiband gate")
    category = DYNAMICS
    params = (
        num("f1", tr("Crossover low/mid"), 40, 1000, 250, "Hz", 0, log=True),
        num("f2", tr("Crossover mid/high"), 1000, 12000, 4000, "Hz", 0, log=True),
        num("low_threshold", tr("{band} threshold", band=BANDS[0][1]), -80, 0, -50, "dB"),
        num("mid_threshold", tr("{band} threshold", band=BANDS[1][1]), -80, 0, -45, "dB"),
        num("high_threshold", tr("{band} threshold", band=BANDS[2][1]), -80, 0, -50, "dB"),
        num("range", tr("Reduction"), 0, 90, 30, "dB"),
        attack(2),
        release(150),
    )

    def reset(self):
        self.split = BandSplit(self.fs)
        self.dyn = [Dynamics(self.fs) for _ in BANDS]

    def update(self):
        self.split.set(self.p["f1"], self.p["f2"])

    def process(self, x):
        p = self.p
        n = x.shape[-1]
        out = 0.0
        for (key, _), band, dyn in zip(BANDS, self.split(x), self.dyn, strict=True):
            level = dyn.detect(band, 0.5, 20, peak=True)
            target = 1.0 if level > p[f"{key}_threshold"] else db_to_lin(-p["range"])
            out = out + dyn.apply(band, dyn.smooth_gain(target, p["release"], p["attack"], n))
        return out

