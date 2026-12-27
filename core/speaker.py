"""Runs in a process of its own (core/say.py starts it) and keeps one voice loaded, so the first word comes at once: a line of JSON in {"text", "sid", "speed"}, a line out {"wav": base64} or {"error"}.
It talks to the library of sherpa-onnx (Apache 2.0) directly; the layout of its settings belongs to the version named in say.py. If it breaks, only this process is gone, not the app."""
from __future__ import annotations

import array
import base64
import ctypes
import io
import json
import os
import sys
import wave
from pathlib import Path

S, F, I = ctypes.c_char_p, ctypes.c_float, ctypes.c_int32


def _struct(name: str, *fields):
    return type(name, (ctypes.Structure,), {"_fields_": [(f"{t.__name__}{n}" if not isinstance(t, tuple) else t[0], t if not isinstance(t, tuple) else t[1]) for n, t in enumerate(fields)]})


Vits = _struct("Vits", ("model", S), S, ("tokens", S), ("data", S), ("noise", F), ("noise_w", F), ("length", F), S)
Kokoro = _struct("Kokoro", ("model", S), ("voices", S), ("tokens", S), ("data", S), ("length", F), S, S, S)
Matcha, Kitten = _struct("Matcha", S, S, S, S, S, F, F, S), _struct("Kitten", S, S, S, S, F)
Zipvoice, Pocket, Supertonic = _struct("Zipvoice", S, S, S, S, S, S, F, F, F, F), _struct("Pocket", S, S, S, S, S, S, S, I), _struct("Supertonic", S, S, S, S, S, S, S)
Model = _struct("Model", ("vits", Vits), ("threads", I), ("debug", I), ("provider", S), ("matcha", Matcha), ("kokoro", Kokoro), ("kitten", Kitten), ("zipvoice", Zipvoice), ("pocket", Pocket), ("supertonic", Supertonic))
Config = _struct("Config", ("model", Model), S, ("sentences", I), S, ("silence", F))
Audio = _struct("Audio", ("samples", ctypes.POINTER(F)), ("n", I), ("rate", I))


def load(library: Path, folder: Path, threads: int):
    if os.name == "nt":
        os.add_dll_directory(str(library.parent))
    lib = ctypes.CDLL(str(library))
    path = lambda p: str(p).encode("utf-8")      # noqa: E731
    model, c = next(iter(sorted(folder.glob("*.onnx")))), Config()
    part = c.model.kokoro if (folder / "voices.bin").is_file() else c.model.vits
    part.model, part.tokens, part.data, part.length = path(model), path(folder / "tokens.txt"), path(folder / "espeak-ng-data"), 1.0
    if part is c.model.kokoro or (folder / "voices.bin").is_file():
        c.model.kokoro.voices = path(folder / "voices.bin")
    else:
        c.model.vits.noise, c.model.vits.noise_w = .667, .8
    c.model.threads, c.model.provider, c.sentences, c.silence = threads, b"cpu", 1, .2
    lib.SherpaOnnxCreateOfflineTts.restype, lib.SherpaOnnxCreateOfflineTts.argtypes = ctypes.c_void_p, [ctypes.POINTER(Config)]
    lib.SherpaOnnxOfflineTtsGenerate.restype, lib.SherpaOnnxOfflineTtsGenerate.argtypes = ctypes.POINTER(Audio), [ctypes.c_void_p, S, I, F]
    lib.SherpaOnnxDestroyOfflineTtsGeneratedAudio.argtypes = [ctypes.POINTER(Audio)]
    voice = lib.SherpaOnnxCreateOfflineTts(ctypes.byref(c))
    if not voice:
        raise OSError("the voice could not be loaded")
    return lib, voice


def say(lib, voice, text: str, sid: int, speed: float) -> bytes:
    got = lib.SherpaOnnxOfflineTtsGenerate(voice, text.encode("utf-8"), sid, speed)
    if not got or got.contents.n <= 0:
        raise ValueError("nothing came out")
    try:
        a = got.contents
        pcm = array.array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in a.samples[:a.n]))
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(a.rate)
            w.writeframes(pcm.tobytes())
        return out.getvalue()
    finally:
        lib.SherpaOnnxDestroyOfflineTtsGeneratedAudio(got)


def main() -> None:
    out, sys.stdout = sys.stdout, sys.stderr
    tell = lambda d: (out.write(json.dumps(d) + "\n"), out.flush())      # noqa: E731
    try:
        lib, voice = load(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
    except Exception as exc:
        return tell({"error": f"{type(exc).__name__}: {exc}"})
    tell({"ready": True})
    for line in sys.stdin:
        try:
            ask = json.loads(line)
            tell({"wav": base64.b64encode(say(lib, voice, str(ask["text"]), int(ask.get("sid") or 0), float(ask.get("speed") or 1))).decode()})
        except Exception as exc:
            tell({"error": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    main()
