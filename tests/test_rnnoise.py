import numpy as np
import pytest

from tuxmeeter.effects import create_effect, new_effect_cfg, rnnoise


class FakeLib:
    def __init__(self):
        self.created = 0

    def rnnoise_create(self, _model):
        self.created += 1
        return self.created

    def rnnoise_destroy(self, _ptr):
        pass

    def rnnoise_process_frame(self, _ptr, out_ptr, in_ptr):
        inp = np.ctypeslib.as_array(in_ptr, shape=(rnnoise.FRAME,))
        out = np.ctypeslib.as_array(out_ptr, shape=(rnnoise.FRAME,))
        out[:] = inp * 0.5
        return 0.9 if np.max(np.abs(inp)) > 10000 else 0.05


@pytest.fixture
def fake(monkeypatch):
    lib = FakeLib()
    monkeypatch.setattr(rnnoise, "load_library", lambda: lib)
    return lib


def run(signal, **params):
    cfg = new_effect_cfg("rnnoise")
    cfg["params"].update(params)
    fx = create_effect(cfg, 48000)
    assert fx.error == ""
    return np.concatenate([fx.process(signal[:, i:i + 512]) for i in range(0, signal.shape[1], 512)], axis=1)


def test_speech_passes_through_denoiser(fake):
    loud = np.full((2, 48000), 0.5)
    out = run(loud, hold=0)
    assert out[0, 0] == 0
    assert out[0, -1] == pytest.approx(0.25)


def test_non_speech_is_gated_after_hold(fake):
    quiet = np.full((2, 48000), 0.1)
    out = run(quiet, hold=100)
    assert np.max(np.abs(out[:, 24000:])) == 0


def test_mono_input_uses_one_state(fake):
    run(np.full((2, 4800), 0.5))
    assert fake.created == 2


def test_missing_library_bypasses(monkeypatch):
    monkeypatch.setattr(rnnoise, "load_library", lambda: None)
    fx = create_effect(new_effect_cfg("rnnoise"), 48000)
    assert fx.error
    x = np.ones((2, 256))
    assert np.array_equal(fx.process(x), x)


def test_wrong_sample_rate(fake):
    fx = create_effect(new_effect_cfg("rnnoise"), 44100)
    assert "48000" in fx.error
