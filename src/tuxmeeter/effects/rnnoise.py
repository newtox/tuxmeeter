import ctypes
import ctypes.util
import importlib.util
import os
from pathlib import Path

import numpy as np

from ..i18n import tr
from .base import Effect, num, register

FRAME = 480
RATE = 48000
SCALE = 32768.0

_lib = None


def library_candidates():
    env = os.environ.get("TUXMEETER_RNNOISE")
    if env:
        yield Path(env)
    yield Path(__file__).resolve().parent.parent / "lib" / "librnnoise.so"
    try:
        spec = importlib.util.find_spec("pyrnnoise")
    except (ImportError, ValueError):
        spec = None
    if spec is not None and spec.origin:
        yield Path(spec.origin).parent / "librnnoise.so"
    found = ctypes.util.find_library("rnnoise")
    if found:
        yield Path(found)


def missing_message():
    return tr("RNNoise was not found. Install it with: pip install --user --no-deps pyrnnoise")


def load_library():
    global _lib
    if _lib is not None:
        return _lib
    for candidate in library_candidates():
        try:
            lib = ctypes.CDLL(str(candidate))
        except OSError:
            continue
        lib.rnnoise_create.argtypes = [ctypes.c_void_p]
        lib.rnnoise_create.restype = ctypes.c_void_p
        lib.rnnoise_destroy.argtypes = [ctypes.c_void_p]
        lib.rnnoise_process_frame.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float),
                                              ctypes.POINTER(ctypes.c_float)]
        lib.rnnoise_process_frame.restype = ctypes.c_float
        _lib = lib
        return lib
    return None


class _State:
    def __init__(self, lib):
        self.lib = lib
        self.ptr = lib.rnnoise_create(None)
        self.inp = np.zeros(FRAME, dtype=np.float32)
        self.out = np.zeros(FRAME, dtype=np.float32)
        self.inp_ptr = self.inp.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        self.out_ptr = self.out.ctypes.data_as(ctypes.POINTER(ctypes.c_float))

    def run(self, frame):
        self.inp[:] = frame * SCALE
        vad = self.lib.rnnoise_process_frame(self.ptr, self.out_ptr, self.inp_ptr)
        return self.out / SCALE, float(vad)

    def __del__(self):
        try:
            if self.ptr:
                self.lib.rnnoise_destroy(self.ptr)
        except (AttributeError, OSError):
            pass


@register
class VoiceDenoiser(Effect):
    kind = "rnnoise"
    name = tr("Voice denoiser (RNNoise)")
    category = tr("Voice")
    params = (
        num("vad", tr("Voice threshold"), 0, 99, 60, "%", 0),
        num("hold", tr("Hold"), 0, 1000, 250, "ms", 0),
        num("mix", tr("Mix"), 0, 100, 100, "%", 0),
    )

    def reset(self):
        self.error = ""
        self.lib = load_library()
        if self.lib is None:
            self.error = missing_message()
            return
        if int(self.fs) != RATE:
            self.error = tr("RNNoise needs 48000 Hz, the audio graph runs at {rate} Hz.", rate=int(self.fs))
            self.lib = None
            return
        self.states = [_State(self.lib), _State(self.lib)]
        self.fifo_in = np.zeros((2, 0))
        self.fifo_out = np.zeros((2, FRAME))
        self.gate = 1.0
        self.hold_left = 0

    def frame(self, chunk):
        p = self.p
        mono = np.allclose(chunk[0], chunk[1])
        clean0, vad0 = self.states[0].run(chunk[0])
        if mono:
            clean, vad = np.array((clean0, clean0)), vad0
        else:
            clean1, vad1 = self.states[1].run(chunk[1])
            clean, vad = np.array((clean0, clean1)), max(vad0, vad1)
        threshold = p["vad"] / 100
        if vad >= threshold:
            self.hold_left = int(p["hold"] * 1e-3 * self.fs)
            target = 1.0
        elif self.hold_left > 0:
            self.hold_left -= FRAME
            target = 1.0
        else:
            target = 0.0
        ramp = np.linspace(self.gate, target, FRAME)
        self.gate = target
        mix = p["mix"] / 100
        return (clean * ramp) * mix + chunk * (1 - mix)

    def process(self, x):
        if self.lib is None:
            return x
        n = x.shape[-1]
        self.fifo_in = np.concatenate([self.fifo_in, x], axis=1)
        produced = []
        while self.fifo_in.shape[1] >= FRAME:
            produced.append(self.frame(self.fifo_in[:, :FRAME]))
            self.fifo_in = self.fifo_in[:, FRAME:]
        if produced:
            self.fifo_out = np.concatenate([self.fifo_out, *produced], axis=1)
        out = self.fifo_out[:, :n]
        self.fifo_out = self.fifo_out[:, n:]
        return out
