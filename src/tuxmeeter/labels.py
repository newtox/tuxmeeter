from .i18n import tr


def default_name(key):
    return key


def channel_name(cfg, key):
    """The channel's custom name, or its key if it has none."""
    return cfg["name"] or default_name(key)


def labeled(cfg, key):
    """The key together with the custom name, e.g. "A1 · Speakers"."""
    return f"{key} · {cfg['name']}" if cfg["name"] else key


def band_types():
    """The EQ band types as (label, type) for the type menu."""
    return [(tr("Bell"), "peak"), (tr("Low shelf"), "lowshelf"), (tr("High shelf"), "highshelf"),
            (tr("High-pass"), "highpass"), (tr("Low-pass"), "lowpass"), (tr("Band-pass"), "bandpass"),
            (tr("Notch"), "notch")]
