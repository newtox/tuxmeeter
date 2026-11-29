from tuxmeeter.config import default_config, merge_config


def test_theme_and_window_defaults():
    cfg = default_config()
    assert cfg["theme"] == "dark"
    assert cfg["window"] is None


def test_theme_and_window_are_kept():
    cfg = merge_config({"theme": "light", "window": [900, 760]})
    assert cfg["theme"] == "light"
    assert cfg["window"] == [900, 760]


def test_invalid_theme_and_window_are_ignored():
    cfg = merge_config({"theme": "neon", "window": [0, "x"]})
    assert cfg["theme"] == "dark"
    assert cfg["window"] is None


def test_saved_defaults_are_validated():
    cfg = merge_config({"defaults": {"sink": "V2", "source": "A1"}})
    assert cfg["defaults"] == {"sink": "V2", "source": None}
