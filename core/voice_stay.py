"""STAY WITH THE VOICE THAT STARTED (his word, 12-27 16:31: no lock to his voice; "it just needs to understand that there's going to be other voices in the background and not pick up the extra voices. Stay with the one that started the conversation").
Nothing has to be taught: the first voice of a conversation is taken as it is, the others are left out until the conversation is over (go to sleep, switched off, the wake words, or a long silence of that voice). It gets to know the voice better with every sentence.
Has he taught it his voice too (core/my_voice.py), and is it he who starts, those samples count as well. Nothing of this is kept on the disk. The reckoning: core/voice_match.py."""
from __future__ import annotations

import threading
import time
from array import array

from . import voice_match

MOST, FIRST = 10, 3                                   # samples of one conversation; the first ones stay always
LOOSE = {1: 4.0, 2: 3.0, 3: 2.0, 4: 1.0}              # so few samples: so much less strict (steps of "how strict"), measured, see docs/2-APP.md
SURE, LONG = .06, 1.4                                 # so far over the limit, and so long, a sentence becomes a sample too
_lock = threading.Lock()
_now: dict = {"talk": "", "rows": [], "at": 0.0, "taught": False, "before": []}      # before: the voice that had it, when another took over after a long silence


def begin(talk: str = "") -> None:
    """A new conversation: whoever speaks next is the one."""
    with _lock:
        _now.update(talk=talk, rows=[], at=0.0, taught=False, before=[])


def take(rows: list) -> None:
    """He says himself: this voice."""
    with _lock:
        if rows:
            _now.update(rows=rows[:MOST], at=time.monotonic(), before=[])


def knows() -> int:
    return len(_now["rows"])


def _found(whose: str, cut: list[dict], score: float = 0.0, need: float = 0.0) -> dict:
    return {"whose": whose, "score": score, "need": need, "parts": cut}


def _start(sound: array, voices, taught: list, strict: float) -> dict:
    """The first piece. Its first voice is the one; somebody else behind it is left out already."""
    cut = voice_match.parts(sound)
    if not cut:
        return _found("none", [])
    long = sum(p["seconds"] for p in cut)
    if long < voice_match.SHORT:                      # "hey", "yes": taken as it is, the next sentence decides whose conversation it is
        return _found("mine", [{**p, "mine": True} for p in cut])
    rows = voices([sound[p["from"]:p["to"]] for p in cut])
    lead = next((n for n, (p, r) in enumerate(zip(cut, rows)) if r and p["seconds"] >= 1), None)
    if lead is None:
        return _found("mine", [{**p, "mine": True} for p in cut])
    limit = lambda p: voice_match.need(p["seconds"], strict - LOOSE[1])
    over = [1.0 if n <= lead else voice_match.alike(r, [rows[lead]]) - limit(p) for n, (p, r) in enumerate(zip(cut, rows))]
    for p, mine, o in zip(cut, voice_match.labels(over, [p["seconds"] for p in cut]), over):
        p.update(mine=mine, score=round(o, 3), need=0.0)
    mine = [r for p, r in zip(cut, rows) if p["mine"] and r and p["seconds"] >= 1]
    known = bool(taught) and max(voice_match.alike(r, taught) for r in mine) >= voice_match.need(min(3, long), strict)
    _now.update(rows=mine[:MOST], at=time.monotonic(), taught=known)
    return _found("mine" if all(p["mine"] for p in cut) else "mixed", cut, 1.0)


def sift(sound: array, voices, talk: str, strict: float = 5, again: float = 180, taught: list | None = None) -> dict:
    """As voice_match.sift. talk: the number of the conversation. again: after so many seconds without that voice, whoever speaks next is the new one."""
    taught = taught or []
    with _lock:
        if talk != _now["talk"]:
            _now.update(talk=talk, rows=[], at=0.0, taught=False, before=[])
        if _now["rows"] and time.monotonic() - _now["at"] > again:
            _now.update(rows=[], taught=False, before=_now["before"] or _now["rows"])
        if not _now["rows"] and _now["before"]:
            first = voice_match.sift(sound, voices, _now["before"], strict - LOOSE.get(len(_now["before"]), 0))
            if first["whose"] in ("mine", "mixed", "unsure"):
                _now.update(rows=_now["before"], at=time.monotonic(), before=[])
                return first
        if not _now["rows"]:
            return _start(sound, voices, taught, strict)
        if _now["before"]:                            # is it the first voice again? Then it has the word at once
            first = voice_match.sift(sound, voices, _now["before"], strict - LOOSE.get(len(_now["before"]), 0))
            if first["whose"] in ("mine", "mixed") and voice_match.sift(sound, voices, _now["rows"], strict)["score"] < first["score"]:
                _now.update(rows=_now["before"], at=time.monotonic(), before=[])
                return first
        own = _now["rows"]
        rows = []

        def once(pieces):                             # the rows of the parts are used again below
            out = voices(pieces)
            if not rows:
                rows.extend(out)
            return out
        found = voice_match.sift(sound, once, own + (taught if _now["taught"] else []), strict - (0 if _now["taught"] else LOOSE.get(len(own), 0)))
        if found["whose"] in ("mine", "mixed"):
            _now["at"] = time.monotonic()
            for p, row in zip(found["parts"], rows):
                if row and p["mine"] and p["seconds"] >= LONG and p.get("score", 0) - p.get("need", 0) >= SURE:
                    own.append(row)
            if len(own) > MOST:
                _now["rows"] = own[:FIRST] + own[FIRST - MOST:]
        return found
