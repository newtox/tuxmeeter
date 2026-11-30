import numpy as np
import pytest

from tuxmeeter.config import default_config
from tuxmeeter.constants import BUSES, INPUTS
from tuxmeeter.mixer import Mixer

FS = 48000


def blocks(frames=256, **levels):
    return {k: np.full((2, frames), levels.get(k, 0.0)) for k in INPUTS}


def mixer(cfg):
    for key in INPUTS:
        cfg["inputs"][key]["routes"] = []
    cfg["inputs"]["HW1"]["routes"] = ["B1"]
    return Mixer(cfg, FS)


def test_monitor_sends_input_to_monitor_bus_at_monitor_level():
    cfg = default_config()
    cfg["monitor"] = {"bus": "A1", "gain_db": -6.0}
    cfg["inputs"]["HW1"]["monitor"] = True
    out = mixer(cfg).run(blocks(HW1=0.5), 256)
    assert out["A1"][0, -1] == pytest.approx(0.5 * 10 ** (-6 / 20))
    assert out["B1"][0, -1] == pytest.approx(0.5)
    assert out["A2"][0, -1] == 0


def test_monitor_is_pre_fader_but_respects_mute():
    cfg = default_config()
    cfg["monitor"] = {"bus": "A2", "gain_db": 0.0}
    cfg["inputs"]["HW1"]["monitor"] = True
    cfg["inputs"]["HW1"]["gain_db"] = -60.0
    m = mixer(cfg)
    m.inputs["HW1"].refresh_gain()
    m.inputs["HW1"].gain_cur = m.inputs["HW1"].gain_target
    assert m.run(blocks(HW1=0.5), 256)["A2"][0, -1] == pytest.approx(0.5)
    cfg["inputs"]["HW1"]["mute"] = True
    assert m.run(blocks(HW1=0.5), 256)["A2"][0, -1] == 0


def test_monitor_of_virtual_output_and_hidden_target():
    cfg = default_config()
    cfg["monitor"] = {"bus": "A1", "gain_db": 0.0}
    cfg["buses"]["B1"]["monitor"] = True
    out = mixer(cfg).run(blocks(HW1=0.25), 256)
    assert out["A1"][0, -1] == pytest.approx(0.25)
    cfg["buses"]["A1"]["enabled"] = False
    out = mixer(cfg).run(blocks(HW1=0.25), 256)
    assert out["A1"] is None


def test_outputs_cover_all_buses():
    out = mixer(default_config()).run(blocks(64), 64)
    assert set(out) == set(BUSES)


def test_solo_silences_the_other_inputs():
    cfg = default_config()
    m = mixer(cfg)
    cfg["inputs"]["V1"]["routes"] = ["B1"]
    m.refresh_routes("V1")
    assert m.run(blocks(HW1=0.25, V1=0.25), 256)["B1"][0, -1] == pytest.approx(0.5)
    cfg["inputs"]["V1"]["solo"] = True
    for _ in range(4):
        out = m.run(blocks(HW1=0.25, V1=0.25), 256)
    assert out["B1"][0, -1] == pytest.approx(0.25)
    cfg["inputs"]["V1"]["solo"] = False
    for _ in range(4):
        out = m.run(blocks(HW1=0.25, V1=0.25), 256)
    assert out["B1"][0, -1] == pytest.approx(0.5)


def test_solo_on_hidden_channel_is_ignored():
    cfg = default_config()
    m = mixer(cfg)
    cfg["inputs"]["V3"]["solo"] = True
    cfg["inputs"]["V3"]["enabled"] = False
    for _ in range(4):
        out = m.run(blocks(HW1=0.5), 256)
    assert out["B1"][0, -1] == pytest.approx(0.5)


def test_solo_silences_monitor_of_other_inputs():
    cfg = default_config()
    cfg["monitor"] = {"bus": "A2", "gain_db": 0.0}
    cfg["inputs"]["HW1"]["monitor"] = True
    cfg["inputs"]["V1"]["solo"] = True
    out = mixer(cfg).run(blocks(HW1=0.5), 256)
    assert out["A2"][0, -1] == 0
