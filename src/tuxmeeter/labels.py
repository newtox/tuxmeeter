from .i18n import tr


def default_name(key):
    return {
        "HW1": tr("Microphone"), "HW2": tr("Input 2"), "HW3": tr("Input 3"),
        "V1": tr("Desktop"), "V2": tr("Browser"), "V3": tr("Music"), "V4": tr("Game"), "V5": tr("Voice chat"),
        "A1": tr("Headphones"), "A2": tr("Speakers"), "A3": tr("Output 3"), "A4": tr("Output 4"), "A5": tr("Output 5"),
        "B1": tr("Voice mic"), "B2": tr("Stream"), "B3": tr("Recording"),
    }[key]


def channel_name(cfg, key):
    return cfg["name"] or default_name(key)


def band_types():
    return [(tr("Bell"), "peak"), (tr("Low shelf"), "lowshelf"), (tr("High shelf"), "highshelf"),
            (tr("High-pass"), "highpass"), (tr("Low-pass"), "lowpass"), (tr("Band-pass"), "bandpass"),
            (tr("Notch"), "notch")]
