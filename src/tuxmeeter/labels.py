from .i18n import tr


def default_name(key):
    return key


def channel_name(cfg, key):
    return cfg["name"] or default_name(key)


def labeled(cfg, key):
    return f"{key} · {cfg['name']}" if cfg["name"] else key


def band_types():
    return [(tr("Bell"), "peak"), (tr("Low shelf"), "lowshelf"), (tr("High shelf"), "highshelf"),
            (tr("High-pass"), "highpass"), (tr("Low-pass"), "lowpass"), (tr("Band-pass"), "bandpass"),
            (tr("Notch"), "notch")]
