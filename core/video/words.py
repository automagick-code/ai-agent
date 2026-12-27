"""WHAT IS SAID IN A VIDEO, with time marks: the sound in pieces of ten minutes through the listening program the microphone uses (core/voice.py), on the processor. Every piece is kept at once, so Stop costs at most one."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from core import voice

from . import ffmpeg

PIECE = 600                                           # seconds
MISSING = "No listening model is here yet, so nothing can be heard. The user gets one with a click: Settings, Chat, Voice."


def ready(base, model: str = "") -> tuple[Path, Path] | None:
    """(program, model file)"""
    exe, here = voice.program(base), voice.models(base)
    if not exe or not here:
        return None
    return exe, voice.home(base) / voice.MODELS[model if model in here else here[0]][0]


def piece(base, exe: Path, model: Path, path, at: float, length: float, stop) -> tuple[list, str]:
    """([[from, to, text], ...] in seconds of the video, language)"""
    with tempfile.TemporaryDirectory(dir=voice.home(base), prefix=".heard-", ignore_cleanup_errors=True) as d:
        sound, out = Path(d) / "a.wav", Path(d) / "a"
        ffmpeg.run(base, ["-ss", f"{at:.3f}", "-t", f"{length:.3f}", "-i", str(path), "-vn", "-sn", "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(sound)], stop)
        if sound.stat().st_size < 16000:              # less than half a second of sound
            return [], ""
        ffmpeg.go([str(exe), "-m", str(model), "-f", str(sound), "-np", "-oj", "-of", str(out), "-l", "en" if ".en" in model.name else "auto", "-t", str(max(2, min(8, (os.cpu_count() or 4) // 2))), *voice._more(base, exe, "")],
                  stop, seconds=120 + length * 6, cwd=str(exe.parent))
        try:
            got = json.loads(Path(f"{out}.json").read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            raise ValueError("The listening program gave no text with times. Get its newest version under General, Updates.") from None
    rows = []
    for s in got.get("transcription") or []:
        text, off = voice.clean(str(s.get("text") or "")), s.get("offsets") or {}
        if text:
            rows.append([round(at + int(off.get("from") or 0) / 1000, 2), round(at + min(length, int(off.get("to") or 0) / 1000), 2), text])
    return rows, str((got.get("result") or {}).get("language") or "")


def tidy(rows: list) -> list:
    """The listener turns music and noise into one sentence again and again: more than twice in a row is once."""
    out: list = []
    for r in rows:
        if len(out) >= 2 and out[-1][2] == out[-2][2] == r[2]:
            out[-1][1] = r[1]
        else:
            out.append(list(r))
    return out


def hear(base, path, length: float, have: dict | None, save, model: str = "", stop=lambda: False, tell=lambda t, part=None: None) -> dict:
    """{rows, to, language, model, done}. have: what is there from last time; save(words) after every piece."""
    got = ready(base, model)
    if not got:
        raise ValueError(MISSING)
    exe, file = got
    words = have if have and have.get("model") == file.name else {"rows": [], "to": 0.0, "language": "", "model": file.name, "done": False}
    while not words["done"]:
        at = words["to"]
        if length - at < .5:
            words["done"] = True
        else:
            tell(f"Listening: {ffmpeg.clock(at)} of {ffmpeg.clock(length)}", at / length)
            size = min(PIECE, length - at)
            rows, language = piece(base, exe, file, path, at, size, stop)
            to = at + size
            if to < length - .5 and len(rows) > 1 and rows[-1][0] > at + size / 2:      # a sentence cut in two: the next piece begins with it
                to = rows.pop()[0]
            words = {**words, "rows": tidy(words["rows"] + rows), "to": round(to, 2), "language": words["language"] or language, "done": length - to < .5}
        save(words)
    return words


def lines(rows: list, every: float = 30) -> list[tuple[float, str]]:
    """Sentences put together to pieces of about half a minute, each with its time: fewer signs for the model to read."""
    out: list = []
    for at, to, text in rows:
        if out and at - out[-1][0] < every:
            out[-1][1] += " " + text
        else:
            out.append([at, text])
    return [(a, t) for a, t in out]


def text(rows: list, start: float = 0, end: float = 1e9, every: float = 30) -> str:
    return "\n".join(f"[{ffmpeg.clock(at)}] {t}" for at, t in lines([r for r in rows if r[1] > start and r[0] < end], every))


def srt(rows: list) -> str:
    """Subtitles; [[from, to, text], ...]"""
    def mark(s):
        ms = round(max(0, s) * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    return "\n".join(f"{n}\n{mark(a)} --> {mark(max(b, a + .3))}\n{t}\n" for n, (a, b, t) in enumerate(rows, 1))
