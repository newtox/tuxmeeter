import math
from dataclasses import dataclass

import numpy as np

from ..dsp import db_to_lin, lin_to_db


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    minimum: float = 0.0
    maximum: float = 1.0
    default: float | int | bool | str = 0.0
    unit: str = ""
    decimals: int = 1
    kind: str = "float"
    choices: tuple = ()
    log: bool = False


def num(key, label, minimum, maximum, default, unit="", decimals=1, log=False):
    """A decimal parameter with a slider. log makes the slider logarithmic, e.g. for frequencies."""
    return Param(key, label, minimum, maximum, default, unit, decimals, "float", (), log)


def integer(key, label, minimum, maximum, default, unit=""):
    return Param(key, label, minimum, maximum, default, unit, 0, "int")


def toggle(key, label, default=False):
    return Param(key, label, 0, 1, default, kind="bool")


def choice(key, label, choices, default):
    return Param(key, label, default=default, kind="choice", choices=tuple(choices))


def file(key, label):
    """A parameter that holds a file path, e.g. an impulse response."""
    return Param(key, label, default="", kind="file")


class Effect:
    kind = ""
    name = ""
    category = ""
    params = ()

    def __init__(self, cfg, fs):
        self.cfg = cfg
        self.fs = fs
        self.reset()
        self.update()

    @property
    def p(self):
        """The effect's current parameters from the config."""
        return self.cfg["params"]

    def reset(self):
        """Clears the effect's internal state. Overridden by effects that have one."""
        pass

    def update(self):
        """Applies changed parameters. Overridden by effects that precompute something from them."""
        pass

    def process(self, x):
        """Processes a block of shape (channels, samples) and returns the result. The default passes it through."""
        return x


class Dynamics:
    def __init__(self, fs):
        self.fs = fs
        self.env = 0.0
        self.gain = 1.0

    def coef(self, ms, n):
        """The smoothing factor for a block of n samples with the given time constant in ms."""
        return math.exp(-n / (max(ms, 0.01) * 1e-3 * self.fs))

    def detect(self, x, attack, release, peak=False):
        """Follows the input level with the given attack and release, as peak or RMS.
        Returns the smoothed level in dB.
        """
        n = x.shape[-1]
        if not n:
            return lin_to_db(self.env)
        level = float(np.max(np.abs(x))) if peak else float(np.sqrt(np.mean(x * x)))
        c = self.coef(attack if level > self.env else release, n)
        self.env = c * self.env + (1 - c) * level
        return lin_to_db(self.env)

    def smooth_gain(self, target, attack, release, n):
        """Moves the gain towards the target, faster when it goes down (attack) than up (release)."""
        c = self.coef(attack if target < self.gain else release, n)
        return target + (self.gain - target) * c

    def apply(self, x, target):
        """Applies the gain to the block, ramped from the previous gain so changes don't click."""
        n = x.shape[-1]
        if target == self.gain:
            out = x * target
        else:
            out = x * np.linspace(self.gain, target, n)
        self.gain = target
        return out


def compressor_gain_db(level, threshold, ratio, knee):
    """How many dB a compressor turns the level down, with a soft knee around the threshold.
    Returns 0 or a negative value.
    """
    over = level - threshold
    slope = 1 / max(ratio, 1.0) - 1
    if knee > 0 and -knee / 2 < over < knee / 2:
        return slope * (over + knee / 2) ** 2 / (2 * knee)
    return slope * over if over > 0 else 0.0


def expander_gain_db(level, threshold, ratio, depth):
    """How many dB an expander or gate turns the level down below the threshold, at most depth.
    Returns 0 or a negative value.
    """
    under = threshold - level
    if under <= 0:
        return 0.0
    return max(-under * (max(ratio, 1.0) - 1), -depth)


REGISTRY = {}


def register(cls):
    """Class decorator that makes an effect available under its kind."""
    REGISTRY[cls.kind] = cls
    return cls


def effect_types():
    """All registered effect classes, sorted by name for the add menu."""
    return sorted(REGISTRY.values(), key=lambda c: c.name.casefold())


def default_params(kind):
    return {p.key: p.default for p in REGISTRY[kind].params}


def normalize_params(kind, params):
    """Checks stored parameters against the effect's definition.
    Values are kept in range, missing or broken ones get their default.
    """
    out = default_params(kind)
    for p in REGISTRY[kind].params:
        if p.key not in (params or {}):
            continue
        value = params[p.key]
        try:
            if p.kind == "bool":
                out[p.key] = bool(value)
            elif p.kind == "int":
                out[p.key] = int(min(max(int(value), p.minimum), p.maximum))
            elif p.kind == "float":
                out[p.key] = float(min(max(float(value), p.minimum), p.maximum))
            elif p.kind == "choice":
                if value in [c[0] for c in p.choices]:
                    out[p.key] = value
            else:
                out[p.key] = str(value)
        except (TypeError, ValueError):
            continue
    return out


def new_effect_cfg(kind):
    return {"type": kind, "enabled": True, "params": default_params(kind)}


EQ_SLOT = "eq"


def eq_slot():
    """The entry that marks the EQ's position in the effect list."""
    return {"type": EQ_SLOT}


def normalize_effect_cfg(cfg):
    """Checks an effect from the config file. Returns None for unknown effect types."""
    if isinstance(cfg, dict) and cfg.get("type") == EQ_SLOT:
        return eq_slot()
    if not isinstance(cfg, dict) or cfg.get("type") not in REGISTRY:
        return None
    return {"type": cfg["type"], "enabled": bool(cfg.get("enabled", True)),
            "params": normalize_params(cfg["type"], cfg.get("params"))}


def create_effect(cfg, fs):
    """Creates the running effect for a config. Returns None for unknown types,
    or if the effect can't start, e.g. because its file is missing.
    """
    cls = REGISTRY.get(cfg.get("type"))
    if cls is None:
        return None
    cfg["params"] = normalize_params(cls.kind, cfg.get("params"))
    try:
        return cls(cfg, fs)
    except (OSError, ValueError):
        return None


__all__ = ["Effect", "Dynamics", "db_to_lin", "lin_to_db", "num", "integer", "toggle", "choice", "file",
           "compressor_gain_db", "expander_gain_db", "register"]
