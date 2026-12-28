"""ONLY MY VOICE (his wish, 12-27: "it knows what your voice sounds like, and it eliminates any other sounds that are coming from other people in the room or the television"). His samples, and what is done with a piece that was heard: his goes on, the others' is left out and told, never dropped in silence.
What is kept is no sound but rows of numbers, on this PC only, locked by Windows for his account. The reckoning: core/voice_match.py. The model: core/ear_model.py."""
from __future__ import annotations

import io
import json
import threading
import time
import uuid
import wave
from array import array
from pathlib import Path

from . import ear_model, home, secret_box, voice_match, voice_stay
from .store import JsonStore

RATE = voice_match.RATE
WAYS = {"normal": "Normal", "quiet": "Quiet", "louder": "Louder", "higher": "Higher", "lower": "Lower", "far": "Farther away", "more": "Added later", "self": "Learned by itself"}
ENOUGH, SELF = 2.5, 8                                 # seconds of voice in one recording; the most it learns by itself (then the oldest goes)
MOMENT = 30                                           # seconds: so long after a sentence of his a "yes" counts as his too
_lock = threading.Lock()
_last = {"at": 0.0}


def store(base) -> JsonStore:
    return JsonStore(Path(home.kept(base)) / "my_voice.json", {"model": "", "samples": ""})


def samples(base) -> list[dict]:
    """[{"id", "way", "at", "row"}]"""
    kept = store(base).load()
    if kept["model"] != ear_model.MODEL["name"] or not kept["samples"]:
        return []                                     # rows of another model can not be compared
    try:
        return json.loads(secret_box.open_(kept["samples"])) if isinstance(kept["samples"], str) else kept["samples"]
    except (secret_box.SecretError, ValueError):      # another PC or another Windows account
        return []


def _keep(base, rows: list[dict]) -> None:
    try:
        kept = secret_box.seal(json.dumps(rows))
    except secret_box.SecretError:                    # not Windows
        kept = rows
    store(base).update(model=ear_model.MODEL["name"], samples=kept if rows else "")


def view(base) -> dict:
    rows, by = samples(base), {}
    for s in rows:
        by.setdefault(s["way"], []).append(s)
    return {**ear_model.view(base), "samples": len(rows), "taught": len(rows) >= 3, "ways": [{"id": w, "title": t, "n": len(by.get(w, [])), "at": max((s["at"] for s in by.get(w, [])), default=0)} for w, t in WAYS.items()]}


def read(sound: bytes) -> array:
    try:
        with wave.open(io.BytesIO(sound)) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2):
                return array("h", w.readframes(w.getnframes()))
    except (wave.Error, EOFError):
        pass
    raise ValueError("The sound could not be read.")


def write(sound: array) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(sound.tobytes())
    return out.getvalue()


def _voices(base):
    return lambda pieces: ear_model.voices(base, [p.tobytes() for p in pieces])


def learn(base, sound: bytes, way: str = "more") -> dict:
    """One recording becomes a few samples. odd: it does not sound like the ones before; he is told, and decides."""
    if way not in WAYS or way == "self":
        raise ValueError("There is no such recording.")
    pcm = read(sound)
    cut = voice_match.parts(pcm)
    if sum(p["seconds"] for p in cut) < ENOUGH:
        raise ValueError("Too little was heard. Read all of it, a bit nearer to the microphone.")
    rows = [r for r in _voices(base)([pcm[p["from"]:p["to"]] for p in cut]) if r]
    with _lock:
        there = samples(base)
        like = [voice_match.alike(r, [s["row"] for s in there]) for r in rows]
        _keep(base, there + [{"id": uuid.uuid4().hex[:8], "way": way, "at": int(time.time()), "row": r} for r in rows])
    return {"added": len(rows), "odd": bool(there) and sum(like) / max(1, len(like)) < voice_match.need(2, 1)}


def forget(base, way: str) -> None:
    """All samples of one kind, or "all"."""
    with _lock:
        _keep(base, [] if way == "all" else [s for s in samples(base) if s["way"] != way])


def _learn_self(base, found: dict, pcm: array) -> None:
    """Only a long piece that was surely and wholly his, and that sounds a bit different from all there is."""
    if sum(p["seconds"] for p in found["parts"]) < 4 or not .15 <= found["score"] - found["need"] <= .40:
        return
    best = max(found["parts"], key=lambda p: p["seconds"])
    row = _voices(base)([pcm[best["from"]:best["to"]]])[0]
    if not row:
        return
    with _lock:
        there = samples(base)
        own = [s for s in there if s["way"] == "self"]
        _keep(base, [s for s in there if s["way"] != "self"] + [*own, {"id": uuid.uuid4().hex[:8], "way": "self", "at": int(time.time()), "row": row}][-SELF:])


def look(base, sound: bytes, strict: float) -> dict:
    """The live test on the page: whose voice, and how sure."""
    pcm, rows = read(sound), [s["row"] for s in samples(base)]
    if not rows:
        raise ValueError("It does not know your voice yet.")
    found = voice_match.sift(pcm, _voices(base), rows, strict)
    return {**found, "parts": [{"from": round(p["from"] / RATE, 1), "to": round(p["to"] / RATE, 1), "score": p["score"], "need": p["need"], "mine": p["mine"]} for p in found["parts"]]}


def me(base, sound: bytes, learn_it: bool) -> None:
    """He clicked "It was me" at something that was left out: the conversation goes on with this voice. learn_it: it becomes one of his kept samples too."""
    pcm = read(sound)
    cut = voice_match.parts(pcm)
    voice_stay.take([r for r in _voices(base)([pcm[p["from"]:p["to"]] for p in cut]) if r])
    if learn_it:
        learn(base, sound, "more")


def sift(base, sound: bytes, strict: float, short: str, self_learning: bool = False, stay: dict | None = None) -> dict:
    """What goes on to be written down. {"sound": the part that is his or None, "left": [[from, to] in seconds], "unsure": it was too short to tell}. stay: {"talk", "again"}: the voice that began this conversation counts (core/voice_stay.py), not only the taught one. short: what happens then: "wake" only with the wake words, "after" also right after his voice, "all"."""
    rows = [s["row"] for s in samples(base)]
    if len(rows) < 3 and not stay:
        return {"sound": sound, "left": [], "unsure": False}
    pcm = read(sound)
    found = voice_stay.sift(pcm, _voices(base), stay["talk"], strict, stay["again"], rows if len(rows) >= 3 else []) if stay else voice_match.sift(pcm, _voices(base), rows, strict)
    whose, end = found["whose"], len(pcm)
    if whose == "none":
        return {"sound": sound, "left": [], "unsure": False}      # nobody speaks: the listener says so itself
    if whose == "unsure":
        near = short == "all" or short == "after" and time.monotonic() - _last["at"] < MOMENT
        return {"sound": sound, "left": [], "unsure": not near}
    if whose == "other" and sum(p["seconds"] for p in found["parts"]) < voice_match.SHORT:
        return {"sound": sound, "left": [], "unsure": True}       # so little sound can deceive: the wake words, and "stop" while it reads, count all the same
    if whose == "other":
        return {"sound": None, "left": [[0, round(end / RATE, 2)]], "unsure": False}
    _last["at"] = time.monotonic()
    if whose == "mine":
        if self_learning:
            _learn_self(base, found, pcm)
        return {"sound": sound, "left": [], "unsure": False}
    his = array("h")
    for a, b in voice_match.spans(found["parts"], True, end):
        his.extend(pcm[a:b])
        his.extend(array("h", bytes(RATE // 5 * 2)))
    return {"sound": write(his), "left": [[round(a / RATE, 2), round(b / RATE, 2)] for a, b in voice_match.spans(found["parts"], False, end)], "unsure": False}
