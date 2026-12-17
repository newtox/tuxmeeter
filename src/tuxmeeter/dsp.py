import math

import numpy as np
from scipy.signal import sosfilt

IDENTITY = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]


def db_to_lin(db):
    return 10 ** (db / 20)


def lin_to_db(value):
    """Converts a linear level to dB, -180 for silence."""
    return 20 * math.log10(value) if value > 1e-9 else -180.0


def biquad(band, fs):
    """Calculates one EQ band as a second-order filter section (RBJ Audio EQ Cookbook).
    The frequency is kept between 10 Hz and just below Nyquist. Unknown types give a pass-through.

    Args:
        band: A band from the config: type, freq, q and gain.
        fs: The sample rate.

    Returns:
        The section as [b0, b1, b2, 1, a1, a2], normalized to a0 like scipy's sos format.
    """
    kind = band["type"]
    f = min(max(float(band["freq"]), 10.0), fs * 0.45)
    q = max(float(band["q"]), 0.05)
    a = 10 ** (float(band.get("gain", 0.0)) / 40)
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
    elif kind == "bandpass":
        b0, b1, b2 = alpha, 0.0, -alpha
        a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
    elif kind == "notch":
        b0, b1, b2 = 1.0, -2 * cw, 1.0
        a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
    else:
        return list(IDENTITY)
    return [b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]


def sos_for(bands, fs):
    """Turns the bands into scipy's sos array. Without bands it's a single pass-through section."""
    rows = [biquad(b, fs) for b in bands]
    return np.array(rows if rows else [IDENTITY], dtype=np.float64)


def build_sos(eq, fs, force=False):
    """Builds the filter for an EQ, with the preamp folded into the first section.
    Bands that are switched off become pass-through sections, so the filter keeps its shape.

    Args:
        eq: The EQ config.
        fs: The sample rate.
        force: Build it even if the EQ is off, e.g. to draw its curve.

    Returns:
        The sos array, or None if the EQ is off and force isn't set.
    """
    if not (eq["enabled"] or force):
        return None
    rows = [biquad(b, fs) if b.get("on", True) else list(IDENTITY) for b in eq["bands"]] or [list(IDENTITY)]
    g = db_to_lin(float(eq.get("preamp", 0.0)))
    rows[0] = [rows[0][0] * g, rows[0][1] * g, rows[0][2] * g, *rows[0][3:]]
    return np.array(rows, dtype=np.float64)


def sos_response_db(sos, fs, freqs):
    """The filter's gain in dB at the given frequencies, for drawing the EQ curve."""
    z = np.exp(-1j * 2 * np.pi * freqs / fs)
    h = np.ones_like(z)
    for b0, b1, b2, _, a1, a2 in sos:
        h *= (b0 + b1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)
    return 20 * np.log10(np.maximum(np.abs(h), 1e-9))


def response_db(eq, fs, freqs):
    """The EQ's gain in dB at the given frequencies, also if it's switched off."""
    return sos_response_db(build_sos(eq, fs, force=True), fs, freqs)


class Filter:
    def __init__(self, sos=None, channels=2):
        self.channels = channels
        self.sos = None
        self.zi = None
        if sos is not None:
            self.set(sos)

    def set(self, sos):
        """Sets new filter coefficients. The filter state is kept if the number of sections stays the same,
        so changing a band doesn't click.
        """
        sos = np.asarray(sos, dtype=np.float64)
        if self.zi is None or self.zi.shape[0] != sos.shape[0]:
            self.zi = np.zeros((sos.shape[0], self.channels, 2))
        self.sos = sos

    def reset(self):
        """Clears the filter state, e.g. after a pause in the audio."""
        if self.zi is not None:
            self.zi = np.zeros_like(self.zi)

    def __call__(self, x):
        """Filters a block of shape (channels, samples) and keeps the state for the next block."""
        if self.sos is None or not x.shape[-1]:
            return x
        y, self.zi = sosfilt(self.sos, x, axis=-1, zi=self.zi)
        return y


EQ_STEP = object()


class EqState:
    def __init__(self, sos):
        self.sos = sos
        self.zi = np.zeros((sos.shape[0], 2, 2))


class DspChannel:
    def __init__(self, cfg, fs):
        from .effects import create_effect

        self._create_effect = create_effect
        self.cfg = cfg
        self.fs = fs
        self.peak = [0.0, 0.0]
        self.routes = ()
        self.pre = np.zeros((2, 0))
        self.eq_state = None
        self.effects = ()
        self.chain = (EQ_STEP,)
        self.gain_target = 0.0
        self.silenced = False
        self.refresh_gain()
        self.gain_cur = self.gain_target
        self.refresh_eq()
        self.refresh_effects()

    def refresh_gain(self):
        """Recalculates the target volume from the fader, mute and solo."""
        off = self.cfg["mute"] or self.silenced
        self.gain_target = 0.0 if off else db_to_lin(float(self.cfg["gain_db"]))

    def set_silenced(self, on):
        """Mutes the channel because another channel is soloed, without touching its own mute."""
        if on != self.silenced:
            self.silenced = on
            self.refresh_gain()

    def refresh_eq(self):
        """Rebuilds the EQ filter after a change. The filter state carries over if the band count is the same,
        so editing the EQ while audio is playing doesn't click.
        """
        sos = build_sos(self.cfg["eq"], self.fs)
        if sos is None:
            self.eq_state = None
            return
        old = self.eq_state
        state = EqState(sos)
        if old is not None and old.zi.shape == state.zi.shape:
            state.zi = old.zi
        self.eq_state = state

    def refresh_effects(self):
        """Rebuilds the effect chain in the configured order. Existing effects are reused, so they keep their state.
        The EQ is a step in the chain too, at its position in the list or at the end if it isn't listed.
        """
        existing = {id(fx.cfg): fx for fx in self.effects}
        chain, effects = [], []
        for fx_cfg in self.cfg.get("effects", []):
            if fx_cfg.get("type") == "eq":
                if EQ_STEP not in chain:
                    chain.append(EQ_STEP)
                continue
            fx = existing.get(id(fx_cfg))
            if fx is None:
                fx = self._create_effect(fx_cfg, self.fs)
            if fx is not None:
                chain.append(fx)
                effects.append(fx)
        if EQ_STEP not in chain:
            chain.append(EQ_STEP)
        self.effects = tuple(effects)
        self.chain = tuple(chain)

    def effect_for(self, fx_cfg):
        """The running effect for this effect config, or None if there is none."""
        for fx in self.effects:
            if fx.cfg is fx_cfg:
                return fx
        return None

    def process(self, x):
        """Runs a block through the effect chain and the volume, and updates the peak meter.
        Volume changes are ramped over the block, so moving the fader doesn't click.
        self.pre keeps the signal before the volume, for pre-fader sends.
        """
        if not x.shape[1]:
            return x
        for step in self.chain:
            if step is EQ_STEP:
                state = self.eq_state
                if state is not None:
                    x, state.zi = sosfilt(state.sos, x, axis=-1, zi=state.zi)
            elif step.cfg.get("enabled", True):
                x = step.process(x)
        self.pre = x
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
        """Returns the peak per channel since the last call and resets it, for the level meter."""
        p, self.peak = self.peak, [0.0, 0.0]
        return p
