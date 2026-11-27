import numpy as np
import pytest

from tuxmeeter import dsp
from tuxmeeter.config import default_channel, default_eq

FS = 48000


def sine(freq, frames=48000):
    t = np.arange(frames) / FS
    return np.array([np.sin(2 * np.pi * freq * t)] * 2)


def peak_db(x):
    return 20 * np.log10(np.max(np.abs(x[:, -4800:])))


def test_flat_eq_is_transparent():
    eq = default_eq()
    eq["enabled"] = True
    resp = dsp.response_db(eq, FS, np.array([100.0, 1000.0, 10000.0]))
    assert np.allclose(resp, 0, atol=0.01)


@pytest.mark.parametrize("gain", [-12.0, -6.0, 6.0, 12.0])
def test_bell_hits_its_gain(gain):
    eq = default_eq()
    eq["enabled"] = True
    eq["bands"][2].update(freq=1000, gain=gain)
    assert dsp.response_db(eq, FS, np.array([1000.0]))[0] == pytest.approx(gain, abs=0.01)


def test_highpass_cuts_lows():
    eq = default_eq()
    eq["enabled"] = True
    eq["bands"][0].update(type="highpass", freq=200, on=True)
    low, high = dsp.response_db(eq, FS, np.array([50.0, 2000.0]))
    assert low < -20
    assert abs(high) < 0.5


def test_channel_applies_gain_and_eq():
    cfg = default_channel("HW1")
    cfg["gain_db"] = -6.0
    cfg["eq"]["enabled"] = True
    cfg["eq"]["bands"][2].update(freq=1000, gain=6.0)
    ch = dsp.DspChannel(cfg, FS)
    out = np.concatenate([ch.process(block) for block in np.split(sine(1000), 100, axis=1)], axis=1)
    assert peak_db(out) == pytest.approx(0.0, abs=0.2)


def test_mute_silences_after_ramp():
    cfg = default_channel("HW1")
    ch = dsp.DspChannel(cfg, FS)
    cfg["mute"] = True
    ch.refresh_gain()
    ch.process(sine(440, 512))
    assert np.max(np.abs(ch.process(sine(440, 512)))) == 0


def test_peak_meter_resets():
    ch = dsp.DspChannel(default_channel("HW1"), FS)
    ch.process(sine(440, 512) * 0.5)
    assert ch.take_peak()[0] == pytest.approx(0.5, abs=0.01)
    assert ch.take_peak() == [0.0, 0.0]


def test_preamp_shifts_response():
    eq = default_eq()
    eq["enabled"] = True
    eq["preamp"] = -6.0
    assert dsp.response_db(eq, FS, np.array([1000.0]))[0] == pytest.approx(-6.0, abs=0.01)


def test_band_count_change_keeps_running():
    cfg = default_channel("A1")
    cfg["eq"]["enabled"] = True
    ch = dsp.DspChannel(cfg, FS)
    ch.process(sine(440)[:, :512])
    cfg["eq"]["bands"] = cfg["eq"]["bands"][:2]
    ch.refresh_eq()
    assert ch.process(sine(440)[:, :512]).shape == (2, 512)


def test_effect_chain_runs_in_order_and_bypasses():
    cfg = default_channel("HW1")
    cfg["effects"] = [{"type": "gain", "enabled": True, "params": {"gain": -6.0}},
                      {"type": "gain", "enabled": False, "params": {"gain": -20.0}}]
    ch = dsp.DspChannel(cfg, FS)
    assert len(ch.effects) == 2
    out = ch.process(np.ones((2, 512)))
    assert out[0, -1] == pytest.approx(10 ** (-6 / 20))
    first = ch.effects[0]
    cfg["effects"].reverse()
    ch.refresh_effects()
    assert ch.effects[1] is first


def test_rarely_used_channels_start_hidden():
    from tuxmeeter.config import default_config, is_enabled
    cfg = default_config()
    hidden = [k for k in [*cfg["inputs"], *cfg["buses"]] if not is_enabled(cfg, k)]
    assert hidden == ["HW3", "A3", "A4", "A5", "B3"]


def test_eq_slot_sets_position_in_chain():
    cfg = default_channel("V4")
    cfg["eq"]["enabled"] = True
    cfg["eq"]["preamp"] = 12.0
    cfg["effects"] = [{"type": "eq"}, {"type": "limiter", "enabled": True,
                                       "params": {"ceiling": -1.5, "lookahead": 2, "release": 100}}]
    ch = dsp.DspChannel(cfg, FS)
    out = np.concatenate([ch.process(block) for block in np.split(sine(1000), 100, axis=1)], axis=1)
    assert np.max(np.abs(out)) <= 10 ** (-1.5 / 20) + 1e-9
    cfg["effects"].reverse()
    ch.refresh_effects()
    out = np.concatenate([ch.process(block) for block in np.split(sine(1000), 100, axis=1)], axis=1)
    assert np.max(np.abs(out)) > 1.0


def test_no_eq_slot_means_eq_after_effects():
    cfg = default_channel("HW1")
    cfg["effects"] = [{"type": "gain", "enabled": True, "params": {"gain": -6.0}}]
    ch = dsp.DspChannel(cfg, FS)
    assert ch.chain[-1] is dsp.EQ_STEP
