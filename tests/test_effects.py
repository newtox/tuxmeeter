import numpy as np
import pytest
from scipy.io import wavfile

from tuxmeeter.effects import REGISTRY, create_effect, new_effect_cfg, normalize_effect_cfg

FS = 48000
BLOCK = 512


def run(kind, signal, **params):
    cfg = new_effect_cfg(kind)
    cfg["params"].update(params)
    fx = create_effect(cfg, FS)
    assert fx is not None
    return np.concatenate([fx.process(signal[:, i:i + BLOCK]) for i in range(0, signal.shape[1], BLOCK)], axis=1)


def sine(freq=440.0, seconds=2.0, amp=0.5):
    t = np.arange(int(FS * seconds)) / FS
    return np.array([amp * np.sin(2 * np.pi * freq * t)] * 2)


def rms_db(x):
    return 20 * np.log10(np.sqrt(np.mean(x * x)) + 1e-12)


def dominant(x):
    spectrum = np.abs(np.fft.rfft(x[0]))
    return np.argmax(spectrum) * FS / x.shape[1]


@pytest.fixture
def impulse(tmp_path):
    rng = np.random.default_rng(0)
    ir = (rng.standard_normal(FS // 2) * np.exp(-np.arange(FS // 2) / 4000)).astype(np.float32)
    path = tmp_path / "ir.wav"
    wavfile.write(path, 44100, ir)
    return str(path)


@pytest.mark.parametrize("kind", sorted(REGISTRY))
def test_every_effect_keeps_shape_and_stays_finite(kind, impulse):
    rng = np.random.default_rng(1)
    signal = sine() + 0.05 * rng.standard_normal((2, FS * 2))
    params = {"ir": impulse} if kind == "convolver" else {}
    out = run(kind, signal, **params)
    assert out.shape == signal.shape
    assert np.all(np.isfinite(out))


@pytest.mark.parametrize("kind", sorted(REGISTRY))
def test_odd_block_sizes(kind):
    cfg = new_effect_cfg(kind)
    fx = create_effect(cfg, FS)
    for n in (0, 1, 100, 1024, 333):
        assert fx.process(np.zeros((2, n))).shape == (2, n)


def test_compressor_follows_ratio():
    out = run("compressor", sine(), threshold=-20, ratio=4, knee=0)
    expected = -20 + (rms_db(sine()) + 20) / 4
    assert rms_db(out[:, FS:]) == pytest.approx(expected, abs=0.3)


def test_limiter_never_exceeds_ceiling():
    out = run("limiter", sine(amp=2.0), ceiling=-1)
    assert np.max(np.abs(out)) <= 10 ** (-1 / 20) + 1e-9


def test_gate_closes_on_quiet_signal():
    quiet = sine(amp=0.001)
    out = run("gate", quiet, threshold=-30, range=40)
    assert rms_db(out[:, FS:]) == pytest.approx(rms_db(quiet) - 40, abs=1)


@pytest.mark.parametrize("semitones", [12, -5, 3])
def test_pitch_shifts_frequency(semitones):
    out = run("pitch", sine(440), semitones=semitones)
    assert dominant(out[:, FS:]) == pytest.approx(440 * 2 ** (semitones / 12), rel=0.02)


def test_delay_repeats_with_feedback():
    click = np.zeros((2, FS))
    click[:, 0] = 1
    out = run("delay", click, time_l=100, time_r=100, feedback=50, wet=100, dry=0)
    hits = np.nonzero(out[0] > 0.01)[0]
    assert list(hits[:3]) == [4800, 9600, 14400]
    assert out[0, 9600] == pytest.approx(0.5)


def test_noise_reduction_removes_noise_but_keeps_tone():
    rng = np.random.default_rng(2)
    noise = 0.02 * rng.standard_normal((2, FS * 4))
    assert rms_db(run("noise_reduction", noise)[:, FS * 2:]) < rms_db(noise) - 10
    mixed = noise.copy()
    mixed[:, FS * 2:] += sine(300)
    out = run("noise_reduction", mixed)
    assert rms_db(out[:, -FS:]) == pytest.approx(rms_db(sine(300)), abs=1)


def test_filter_highpass_blocks_lows():
    assert rms_db(run("filter", sine(100), type="highpass", freq=2000, slope="4")[:, FS:]) < -80


def test_convolver_with_dirac_is_transparent(tmp_path):
    ir = np.zeros(64, dtype=np.float32)
    ir[0] = 1
    path = tmp_path / "dirac.wav"
    wavfile.write(path, FS, ir)
    signal = sine()
    out = run("convolver", signal, ir=str(path), wet=100, dry=0)
    assert np.allclose(out, signal, atol=1e-6)


def test_convolver_reports_missing_file():
    cfg = new_effect_cfg("convolver")
    cfg["params"]["ir"] = "/does/not/exist.wav"
    fx = create_effect(cfg, FS)
    assert fx.error
    assert np.array_equal(fx.process(sine()[:, :BLOCK]), sine()[:, :BLOCK])


def test_stereo_tools_mono_and_swap():
    signal = np.array([np.ones(16), np.zeros(16)])
    assert np.allclose(run("stereo_tools", signal, mono=True), 0.5)
    assert np.allclose(run("stereo_tools", signal, swap=True), signal[::-1])


def test_normalize_clamps_and_drops_unknown():
    assert normalize_effect_cfg({"type": "nope"}) is None
    cfg = normalize_effect_cfg({"type": "compressor", "params": {"ratio": 999, "threshold": "x", "extra": 1}})
    assert cfg["params"]["ratio"] == 20
    assert cfg["params"]["threshold"] == -18
    assert "extra" not in cfg["params"]


@pytest.mark.parametrize("block", [64, 256, 1024])
def test_limiter_is_smooth_and_never_over(block):
    t = np.arange(FS * 2) / FS
    signal = np.array([1.8 * np.sin(2 * np.pi * 60 * t) + 0.3 * np.sin(2 * np.pi * 3000 * t)] * 2)
    cfg = new_effect_cfg("limiter")
    cfg["params"]["ceiling"] = -1.5
    fx = create_effect(cfg, FS)
    out = np.concatenate([fx.process(signal[:, i:i + block]) for i in range(0, signal.shape[1], block)], axis=1)
    assert np.max(np.abs(out)) <= 10 ** (-1.5 / 20) + 1e-9
    seg = out[0, FS:]
    spectrum = np.abs(np.fft.rfft(seg * np.hanning(seg.size))) ** 2
    freqs = np.fft.rfftfreq(seg.size, 1 / FS)
    splatter = spectrum[(freqs > 6000) & (freqs < 20000)].sum() / spectrum.sum()
    assert 10 * np.log10(splatter) < -80
