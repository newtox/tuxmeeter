import numpy as np

from ..dsp import Filter, biquad
from ..i18n import tr
from .base import Effect, choice, db_to_lin, integer, num, register, toggle

TONE = tr("Tone")
UTILITY = tr("Utility")


@register
class Gain(Effect):
    kind = "gain"
    name = tr("Volume")
    category = UTILITY
    params = (num("gain", tr("Gain"), -40, 24, 0, "dB"),)

    def reset(self):
        self.current = None

    def process(self, x):
        """Applies the gain, ramped over the block when it changes, so it doesn't click."""
        target = db_to_lin(self.p["gain"])
        if self.current is None or self.current == target:
            self.current = target
            return x * target
        y = x * np.linspace(self.current, target, x.shape[-1])
        self.current = target
        return y


@register
class FilterEffect(Effect):
    kind = "filter"
    name = tr("Filter")
    category = TONE
    params = (
        choice("type", tr("Type"), (("lowpass", tr("Low-pass")), ("highpass", tr("High-pass")),
                                    ("bandpass", tr("Band-pass")), ("notch", tr("Notch"))), "highpass"),
        num("freq", tr("Frequency"), 20, 20000, 100, "Hz", 0, log=True),
        num("q", tr("Q"), 0.1, 10, 0.707, "", 2),
        choice("slope", tr("Slope"), (("1", "12 dB/oct"), ("2", "24 dB/oct"), ("3", "36 dB/oct"),
                                      ("4", "48 dB/oct")), "2"),
    )

    def reset(self):
        self.filter = Filter()

    def update(self):
        """Rebuilds the filter. Each slope step adds another 12 dB/oct section."""
        p = self.p
        row = biquad({"type": p["type"], "freq": p["freq"], "q": p["q"]}, self.fs)
        self.filter.set([row] * int(p["slope"]))

    def process(self, x):
        return self.filter(x)


@register
class BassEnhancer(Effect):
    kind = "bass_enhancer"
    name = tr("Bass enhancer")
    category = TONE
    params = (
        num("amount", tr("Amount"), 0, 24, 6, "dB"),
        num("freq", tr("Scope"), 40, 300, 120, "Hz", 0, log=True),
        num("drive", tr("Harmonics"), 1, 10, 4, "", 1),
        num("blend", tr("Blend"), 0, 100, 50, "%", 0),
    )

    def reset(self):
        self.lp = Filter()

    def update(self):
        row = biquad({"type": "lowpass", "freq": self.p["freq"], "q": 0.707}, self.fs)
        self.lp.set([row, row])

    def process(self, x):
        """Adds the low frequencies back, blended with harmonics from soft clipping them.
        The harmonics make the bass audible on small speakers that can't play the fundamental.
        """
        p = self.p
        low = self.lp(x)
        drive = p["drive"]
        harmonics = np.tanh(drive * low) / np.tanh(drive) - low
        blend = p["blend"] / 100
        amount = db_to_lin(p["amount"]) - 1
        return x + amount * ((1 - blend) * low + blend * harmonics * 2)


@register
class BassLoudness(Effect):
    kind = "bass_loudness"
    name = tr("Bass loudness")
    category = TONE
    params = (
        num("loudness", tr("Loudness"), 0, 18, 6, "dB"),
        num("output", tr("Output"), -24, 6, 0, "dB"),
    )

    def reset(self):
        self.filter = Filter()

    def update(self):
        loud = self.p["loudness"]
        self.filter.set([
            biquad({"type": "lowshelf", "freq": 110, "q": 0.6, "gain": loud}, self.fs),
            biquad({"type": "highshelf", "freq": 9000, "q": 0.6, "gain": loud * 0.4}, self.fs),
        ])

    def process(self, x):
        return self.filter(x) * db_to_lin(self.p["output"])


@register
class Exciter(Effect):
    kind = "exciter"
    name = tr("Exciter")
    category = TONE
    params = (
        num("amount", tr("Amount"), 0, 24, 6, "dB"),
        num("freq", tr("Scope"), 1000, 14000, 5000, "Hz", 0, log=True),
        num("drive", tr("Harmonics"), 1, 10, 3, "", 1),
        num("blend", tr("Blend"), 0, 100, 50, "%", 0),
    )

    def reset(self):
        self.hp = Filter()

    def update(self):
        row = biquad({"type": "highpass", "freq": self.p["freq"], "q": 0.707}, self.fs)
        self.hp.set([row, row])

    def process(self, x):
        """Adds the high frequencies back, blended with harmonics from soft clipping them, for more brilliance."""
        p = self.p
        high = self.hp(x)
        drive = p["drive"]
        harmonics = np.tanh(drive * high) / np.tanh(drive) - high
        blend = p["blend"] / 100
        amount = db_to_lin(p["amount"]) - 1
        return x + amount * ((1 - blend) * high + blend * harmonics * 2)


@register
class Crystalizer(Effect):
    kind = "crystalizer"
    name = tr("Crystalizer")
    category = TONE
    params = (
        num("intensity", tr("Intensity"), 0, 10, 2, "", 1),
        num("output", tr("Output"), -24, 6, 0, "dB"),
    )

    def reset(self):
        self.last = np.zeros((2, 1))

    def process(self, x):
        """Sharpens the sound by adding the difference to the previous sample, which lifts the highs."""
        prev = np.concatenate([self.last, x[:, :-1]], axis=1)
        if x.shape[-1]:
            self.last = x[:, -1:]
        k = self.p["intensity"] * 0.25
        return (x + k * (x - prev)) * db_to_lin(self.p["output"])


@register
class Crusher(Effect):
    kind = "crusher"
    name = tr("Crusher")
    category = TONE
    params = (
        integer("bits", tr("Bit depth"), 1, 16, 8, "bit"),
        integer("downsample", tr("Downsampling"), 1, 40, 4, "×"),
        num("mix", tr("Mix"), 0, 100, 100, "%", 0),
    )

    def reset(self):
        self.phase = 0
        self.held = np.zeros((2,))

    def process(self, x):
        """Lowers the sample rate by holding every n-th sample and the bit depth by rounding,
        for a lo-fi sound. The held sample and phase carry over between blocks.
        """
        p = self.p
        n = x.shape[-1]
        if not n:
            return x
        factor = int(p["downsample"])
        positions = self.phase + np.arange(n)
        take = positions % factor == 0
        idx = np.maximum.accumulate(np.where(take, np.arange(n), -1))
        held = np.where(idx >= 0, x[:, np.maximum(idx, 0)], self.held[:, None])
        self.held = held[:, -1].copy()
        self.phase = (self.phase + n) % factor
        steps = 2 ** (int(p["bits"]) - 1)
        crushed = np.round(held * steps) / steps
        mix = p["mix"] / 100
        return (1 - mix) * x + mix * crushed


@register
class Crossfeed(Effect):
    kind = "crossfeed"
    name = tr("Crossfeed")
    category = UTILITY
    params = (
        num("freq", tr("Cutoff"), 300, 2000, 700, "Hz", 0, log=True),
        num("feed", tr("Feed level"), -15, -3, -6, "dB"),
    )

    def reset(self):
        self.lp = Filter()
        self.delay = max(1, int(0.0003 * self.fs))
        self.tail = np.zeros((2, self.delay))

    def update(self):
        self.lp.set([biquad({"type": "lowpass", "freq": self.p["freq"], "q": 0.6}, self.fs)])

    def process(self, x):
        """Mixes a bit of each side, low-passed and slightly delayed, into the other side,
        so headphones sound less like the sound is inside the head.
        """
        n = x.shape[-1]
        cross = self.lp(x[::-1])
        joined = np.concatenate([self.tail, cross], axis=1)
        self.tail = joined[:, n:]
        g = db_to_lin(self.p["feed"])
        return (x + g * joined[:, :n]) / (1 + g / 2)


@register
class StereoTools(Effect):
    kind = "stereo_tools"
    name = tr("Stereo tools")
    category = UTILITY
    params = (
        num("balance", tr("Balance"), -100, 100, 0, "", 0),
        num("width", tr("Stereo width"), 0, 200, 100, "%", 0),
        toggle("mono", tr("Mono")),
        toggle("swap", tr("Swap left/right")),
        toggle("invert_l", tr("Invert left phase")),
        toggle("invert_r", tr("Invert right phase")),
    )

    def process(self, x):
        """Applies swap and phase inversion, then width (mono is width 0) and balance."""
        p = self.p
        left, right = x[0], x[1]
        if p["swap"]:
            left, right = right, left
        if p["invert_l"]:
            left = -left
        if p["invert_r"]:
            right = -right
        mid = (left + right) / 2
        side = (left - right) / 2 * (0.0 if p["mono"] else p["width"] / 100)
        left, right = mid + side, mid - side
        b = p["balance"] / 100
        return np.array((left * min(1.0, 1 - b), right * min(1.0, 1 + b)))


@register
class VoiceSuppressor(Effect):
    kind = "voice_suppressor"
    name = tr("Voice suppressor")
    category = UTILITY
    params = (
        num("amount", tr("Amount"), 0, 100, 100, "%", 0),
        num("low", tr("Lowest frequency"), 60, 1000, 150, "Hz", 0, log=True),
        num("high", tr("Highest frequency"), 1000, 16000, 6000, "Hz", 0, log=True),
    )

    def reset(self):
        self.band = Filter(channels=1)

    def update(self):
        p = self.p
        hp = biquad({"type": "highpass", "freq": p["low"], "q": 0.707}, self.fs)
        lp = biquad({"type": "lowpass", "freq": p["high"], "q": 0.707}, self.fs)
        self.band.set([hp, hp, lp, lp])

    def process(self, x):
        """Removes what's in the center of the mix within the voice range, which is usually the vocals.
        Works like karaoke and only for stereo sources.
        """
        center = self.band(((x[0] + x[1]) / 2)[None, :])
        return x - self.p["amount"] / 100 * center
