"""Runs in a process of its own (core/ear_model.py starts it) and keeps the small model loaded that tells voices apart: a line of JSON in {"pcm": [base64 of 16 bit sound at 16 kHz, ...]}, a line out {"v": [numbers of each voice]} or {"error"}.
It talks to the library of sherpa-onnx directly, the same one that reads aloud (core/speaker.py); the layout of its settings belongs to the version named in say.py. If it breaks, only this process is gone, not the app."""
from __future__ import annotations

import array
import base64
import ctypes
import json
import math
import os
import sys
from pathlib import Path

S, F, I, P = ctypes.c_char_p, ctypes.c_float, ctypes.c_int32, ctypes.c_void_p
RATE = 16000


class Config(ctypes.Structure):
    """SherpaOnnxSpeakerEmbeddingExtractorConfig in c-api.h of 1.13.5."""
    _fields_ = [("model", S), ("threads", I), ("debug", I), ("provider", S)]


def load(library: Path, model: Path, threads: int):
    if os.name == "nt":
        os.add_dll_directory(str(library.parent))
    lib = ctypes.CDLL(str(library))
    for name, back, takes in (("SherpaOnnxCreateSpeakerEmbeddingExtractor", P, [ctypes.POINTER(Config)]), ("SherpaOnnxSpeakerEmbeddingExtractorDim", I, [P]), ("SherpaOnnxSpeakerEmbeddingExtractorCreateStream", P, [P]),
                              ("SherpaOnnxOnlineStreamAcceptWaveform", None, [P, I, ctypes.POINTER(F), I]), ("SherpaOnnxOnlineStreamInputFinished", None, [P]), ("SherpaOnnxSpeakerEmbeddingExtractorIsReady", I, [P, P]),
                              ("SherpaOnnxSpeakerEmbeddingExtractorComputeEmbedding", ctypes.POINTER(F), [P, P]), ("SherpaOnnxSpeakerEmbeddingExtractorDestroyEmbedding", None, [ctypes.POINTER(F)]), ("SherpaOnnxDestroyOnlineStream", None, [P])):
        getattr(lib, name).restype, getattr(lib, name).argtypes = back, takes
    ear = lib.SherpaOnnxCreateSpeakerEmbeddingExtractor(ctypes.byref(Config(str(model).encode("utf-8"), threads, 0, b"cpu")))
    if not ear:
        raise OSError("the model could not be loaded")
    return lib, ear, lib.SherpaOnnxSpeakerEmbeddingExtractorDim(ear)


def voice(lib, ear, size: int, pcm: bytes) -> list[float]:
    """What a voice sounds like, as a row of numbers of length 1. [] = too short."""
    whole = array.array("h", pcm)
    sound = (F * len(whole))(*(x / 32768 for x in whole))
    stream = lib.SherpaOnnxSpeakerEmbeddingExtractorCreateStream(ear)
    try:
        lib.SherpaOnnxOnlineStreamAcceptWaveform(stream, RATE, sound, len(whole))
        lib.SherpaOnnxOnlineStreamInputFinished(stream)
        got = lib.SherpaOnnxSpeakerEmbeddingExtractorComputeEmbedding(ear, stream) if len(whole) > RATE // 4 and lib.SherpaOnnxSpeakerEmbeddingExtractorIsReady(ear, stream) else None
        if not got:
            return []
        row = got[:size]
        lib.SherpaOnnxSpeakerEmbeddingExtractorDestroyEmbedding(got)
    finally:
        lib.SherpaOnnxDestroyOnlineStream(stream)
    long = math.sqrt(math.sumprod(row, row))
    return [round(x / long, 5) for x in row] if long else []


def main() -> None:
    out, sys.stdout = sys.stdout, sys.stderr
    tell = lambda d: (out.write(json.dumps(d) + "\n"), out.flush())      # noqa: E731
    try:
        lib, ear, size = load(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
    except Exception as exc:
        return tell({"error": f"{type(exc).__name__}: {exc}"})
    tell({"ready": True})
    for line in sys.stdin:
        try:
            tell({"v": [voice(lib, ear, size, base64.b64decode(p)) for p in json.loads(line)["pcm"]]})
        except Exception as exc:
            tell({"error": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    main()
