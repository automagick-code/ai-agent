"""WHICH ONE IS BEST FOR MY VOICE? (his question, 12-28: "or if I should just use a bigger model and accept that it's a little more behind"). He reads a few lines; every listening model that is on this PC writes them down, and he sees how long each took and how many words were wrong. Nothing is downloaded.
Other recordings of him do not exist: core/my_voice.py keeps rows of numbers, no sound. These here are only kept when he wants to use them again for the next model (runtime/voice/mine), and go with one click."""
from __future__ import annotations

import difflib
import json
import re
import shutil
import threading
import time
from pathlib import Path

from . import my_voice, said_aloud, tidy_check, voice, voice_server
from .store import JsonStore

LINES = ["Open the folder with my pictures and show me the twelve newest ones, but do not delete anything.",
         "It would be nice if it tested the models that have a possibility (stop here for a moment, as if you think) of beating some of the others.",
         "Please send an e-mail to Walter that I will be about fifteen minutes late on Thursday.",
         "The script should read every line, skip the empty ones, and write the result into a new file.",
         "I would rather keep the old version until we know why the second test failed.",
         "Compare the price of the blue one with the green one and tell me which is cheaper, without buying it."]
CLOSE = 2.0                                           # so many wrong words in 100 more or less are chance with so few lines
_state: dict = {"running": False, "text": "", "error": "", "stop": False}
_TENS, _ONES = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}, {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}


def lines(names: str) -> list[str]:
    """The lines he reads; one more with his own names, they are what goes wrong most."""
    own = said_aloud.listed(names)[:3]
    return LINES + ([f"Ask {' and '.join(own)} about it tomorrow."] if own else [])


def spoken(line: str) -> str:
    return re.sub(r"\s*\([^)]*\)", "", line)


def _words(text: str) -> list[str]:
    """Only what is heard counts: no signs, no capitals, twelve = 12, don't = do not."""
    out: list[str] = []
    for w in tidy_check.words(re.sub(r"\be-?mail", "email", text, flags=re.I).replace("-", " ")):
        w = w.lower()
        if w in _ONES and out and out[-1] in ("20", "30", "40", "50", "60", "70", "80", "90") and 0 < _ONES[w] < 10:
            out[-1] = str(int(out[-1]) + _ONES[w])
        else:
            out.append(str(_TENS.get(w, _ONES.get(w, w))))
    return out


def compare(said: str, heard: str) -> dict:
    """{"wrong", "of", "miss": ["test -> text"]}"""
    a, b = _words(said), _words(heard)
    row = list(range(len(b) + 1))                     # how many words must be changed, put in or taken out
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    miss = [f"{' '.join(a[i:j]) or '(nothing)'} \u2192 {' '.join(b[k:n]) or '(nothing)'}" for kind, i, j, k, n in difflib.SequenceMatcher(None, a, b, False).get_opcodes() if kind != "equal"]
    return {"wrong": row[-1], "of": len(a), "miss": miss}


def best(rows: list[dict]) -> str:
    """The quickest of those that hear about as well as the best one."""
    rows = [r for r in rows if not r.get("error")]
    least = min((r["rate"] for r in rows), default=0)
    return min((r for r in rows if r["rate"] <= least + CLOSE), key=lambda r: r["seconds"])["id"] if rows else ""


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "voice_race.json", {"at": 0, "rows": [], "best": ""})


def _mine(base) -> Path:
    return voice.home(base) / "mine"


def kept(base) -> list[dict]:
    try:
        return [{"text": r["text"], "sound": (_mine(base) / r["file"]).read_bytes()} for r in json.loads((_mine(base) / "lines.json").read_text(encoding="utf-8"))]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def forget(base) -> None:
    shutil.rmtree(_mine(base), ignore_errors=True)


def _keep(base, rows: list[dict]) -> None:
    forget(base)
    _mine(base).mkdir(parents=True)
    for n, r in enumerate(rows):
        (_mine(base) / f"{n}.wav").write_bytes(r["sound"])
    (_mine(base) / "lines.json").write_text(json.dumps([{"text": r["text"], "file": f"{n}.wav"} for n, r in enumerate(rows)]), encoding="utf-8")


def view(base, names: str) -> dict:
    return {**store(base).load(), "lines": lines(names), "kept": len(kept(base)), "here": voice.models(base), **{k: _state[k] for k in ("running", "text", "error")}}


def one(base, model: str, rows: list[dict], names: str) -> dict:
    """One model with all lines. Loading it is measured apart: it happens once, not with each sentence."""
    out, wrong, of, took, miss = {"id": model, "title": voice.TITLES[model], "mb": voice.MODELS[model][1]}, 0, 0, 0.0, []
    try:
        began = time.monotonic()
        voice.hear(base, rows[0]["sound"], model, names)
        load = time.monotonic() - began
        for r in rows:
            if _state["stop"]:
                return {}
            began = time.monotonic()
            got = compare(r["text"], voice.hear(base, r["sound"], model, names))
            took, wrong, of, miss = took + time.monotonic() - began, wrong + got["wrong"], of + got["of"], miss + got["miss"]
    except ValueError as exc:
        return {**out, "error": str(exc)[:200]}
    return {**out, "seconds": round(took / len(rows), 1), "load": round(max(0.0, load - took / len(rows)), 1), "wrong": wrong, "of": of, "rate": round(100 * wrong / max(1, of), 1), "miss": miss[:12]}


def begin(base, rows: list[dict], names: str, keep: bool) -> None:
    """rows: [{"text", "sound": a WAV file}]"""
    for r in rows:
        my_voice.read(r["sound"])                     # says so when it is no sound
    if not rows or not voice.models(base) or not voice.program(base):
        raise ValueError("There is no listening model on this PC yet." if rows else "Nothing was recorded.")
    if _state["running"]:
        raise ValueError("It is running already.")
    _state.update(running=True, text="Starting", error="", stop=False)

    def work():
        try:
            if keep:
                _keep(base, rows)
            out, all_ = [], voice.models(base)
            for n, m in enumerate(all_, 1):
                _state["text"] = f"{voice.TITLES[m]} is listening, {n} of {len(all_)}"
                if got := one(base, m, rows, names):
                    out.append(got)
                if _state["stop"]:
                    return
            store(base).update(at=int(time.time()), rows=out, best=best(out))
        except Exception as exc:
            _state["error"] = f"It stopped: {exc}"
        finally:
            voice_server.stop()                       # the next sentence loads his usual one
            _state.update(running=False, text="")
    threading.Thread(target=work, daemon=True).start()
