import json

import pytest

from tuxmeeter import presets
from tuxmeeter.config import default_config, default_eq

APO = """Preamp: -6.4 dB
Filter 1: ON LSC Fc 105 Hz Gain 5.5 dB Q 0.70
Filter 2: ON PK Fc 220 Hz Gain -3.1 dB Q 0.65
Filter 3: OFF PK Fc 3000 Hz Gain 1.0 dB Q 2.00
Filter 4: ON HSC Fc 10000 Hz Gain -2.0 dB Q 0.70
Filter 5: ON HP Fc 20 Hz
Filter 6: ON PK Fc 6000 Hz Gain -4 dB BW Oct 1
# a comment
"""

EASYEFFECTS = {
    "output": {
        "blocklist": [],
        "plugins_order": ["compressor#0", "equalizer#0", "rnnoise#0", "limiter#0", "autotune#0"],
        "compressor#0": {"bypass": False, "threshold": -24.0, "ratio": 3.0, "attack": 15.0, "release": 120.0,
                         "knee": -6.0, "makeup": 4.0},
        "rnnoise#0": {"bypass": False},
        "limiter#0": {"bypass": True, "threshold": -2.0, "release": 50.0},
        "equalizer#0": {
            "bypass": False, "input-gain": -3.0, "output-gain": 1.0, "num-bands": 3,
            "left": {
                "band0": {"frequency": 60.0, "gain": 4.0, "q": 0.7, "type": "Lo-shelf", "mute": False},
                "band1": {"frequency": 1000.0, "gain": -2.0, "q": 1.4, "type": "Bell", "mute": True},
                "band2": {"frequency": 16000.0, "gain": 0.0, "q": 0.7, "type": "Off", "mute": False},
            },
        },
    }
}


def test_apo_import(tmp_path):
    path = tmp_path / "ParametricEQ.txt"
    path.write_text(APO)
    eq = presets.import_eq(path)
    assert eq["enabled"] is True
    assert eq["preamp"] == pytest.approx(-6.4)
    assert [b["type"] for b in eq["bands"]] == ["lowshelf", "peak", "peak", "highshelf", "highpass", "peak"]
    assert eq["bands"][2]["on"] is False
    assert eq["bands"][4]["q"] == pytest.approx(0.707)
    assert eq["bands"][5]["q"] == pytest.approx(1.414, abs=0.01)


def test_apo_roundtrip(tmp_path):
    path = tmp_path / "eq.txt"
    path.write_text(APO)
    eq = presets.import_eq(path)
    out = tmp_path / "out.txt"
    presets.export_eq(eq, out)
    again = presets.import_eq(out)
    assert len(again["bands"]) == len(eq["bands"])
    for a, b in zip(eq["bands"], again["bands"], strict=True):
        assert a["type"] == b["type"]
        assert a["freq"] == pytest.approx(b["freq"])
        assert a["gain"] == pytest.approx(b["gain"], abs=0.05)
        assert a["q"] == pytest.approx(b["q"], abs=0.001)


def test_json_roundtrip(tmp_path):
    eq = default_eq()
    eq["preamp"] = -2.5
    eq["bands"][2]["gain"] = 4.5
    path = tmp_path / "eq.json"
    presets.export_eq(eq, path)
    assert json.loads(path.read_text())["format"] == presets.EQ_FORMAT
    imported = presets.import_eq(path)
    assert imported["bands"] == eq["bands"]
    assert imported["preamp"] == -2.5


def test_easyeffects_equalizer(tmp_path):
    path = tmp_path / "ee.json"
    path.write_text(json.dumps(EASYEFFECTS))
    eq = presets.import_eq(path)
    assert eq["preamp"] == pytest.approx(-2.0)
    assert [b["type"] for b in eq["bands"]] == ["lowshelf", "peak"]
    assert eq["bands"][1]["on"] is False


def test_easyeffects_effects(tmp_path):
    path = tmp_path / "ee.json"
    path.write_text(json.dumps(EASYEFFECTS))
    chain = presets.import_effects(path)
    assert [fx["type"] for fx in chain] == ["compressor", "eq", "noise_reduction", "limiter"]
    comp = chain[0]["params"]
    assert (comp["threshold"], comp["ratio"], comp["knee"], comp["makeup"]) == (-24, 3, 6, 4)
    assert chain[3]["enabled"] is False
    assert chain[3]["params"]["ceiling"] == -2


def test_effects_roundtrip(tmp_path):
    chain = [{"type": "gate", "enabled": False, "params": {"threshold": -50}}, {"type": "reverb", "params": {}}]
    path = tmp_path / "fx.json"
    presets.export_effects(chain, path)
    again = presets.import_effects(path)
    assert [fx["type"] for fx in again] == ["gate", "reverb"]
    assert again[0]["enabled"] is False
    assert again[0]["params"]["threshold"] == -50


def test_settings_roundtrip(tmp_path):
    cfg = default_config()
    cfg["inputs"]["HW1"]["gain_db"] = -3.0
    cfg["inputs"]["HW1"]["effects"] = [{"type": "compressor", "enabled": True, "params": {"ratio": 6}}]
    cfg["buses"]["A1"]["eq"]["bands"] = cfg["buses"]["A1"]["eq"]["bands"][:2]
    path = tmp_path / "settings.json"
    presets.export_settings(cfg, path)
    loaded = presets.import_settings(path)
    assert loaded["inputs"]["HW1"]["gain_db"] == -3.0
    assert loaded["inputs"]["HW1"]["effects"][0]["params"]["ratio"] == 6
    assert len(loaded["buses"]["A1"]["eq"]["bands"]) == 2


def test_rejects_garbage(tmp_path):
    path = tmp_path / "x.json"
    path.write_text('{"hello": 1}')
    with pytest.raises(presets.PresetError):
        presets.import_eq(path)
    with pytest.raises(presets.PresetError):
        presets.import_effects(path)
    with pytest.raises(presets.PresetError):
        presets.import_settings(path)
    path.write_text("nothing useful here")
    with pytest.raises(presets.PresetError):
        presets.import_eq(path)
