"""HE STOPS TO THINK (his words, 12-28 20:08: "if I get stuck and have to think is when it starts to run into problems"). Each piece between two pauses is written down alone, so that he sees it at once. But alone the listener takes every pause for the end of a sentence, and has no words around it to guess a mumbled one.
So the sound of the pieces that belong together stays here in memory, and as soon as nothing waits they are listened to once more AS ONE (web/voice_again.py), up to 26 seconds; that text takes the place of the quick ones. Measured, see docs/2-APP.md.
Two places, "agent" (the message box) and "cursor" (another program). It ends when he changes the text himself, says an order, says "period", or is silent for long. No sound goes to the disk."""
from __future__ import annotations

import re
import time
from array import array

from . import my_voice

RATE = my_voice.RATE
MOST, GAP = 26.0, 45.0                                # seconds of sound in one go (whisper reads 30 at most, and slower the longer it is); seconds of silence, then it is a new thought
KEEP = .3                                             # of the silence behind a piece so much stays; the page says how long it was
SAID_END = re.compile(r"\b(?:period|full stop|question mark|exclamation (?:mark|point)|new (?:line|paragraph)|next line)\W*$", re.I)
_now: dict[str, dict] = {}


def drop(place: str = "") -> None:
    for p in [place] if place else list(_now):
        _now.pop(p, None)


def same(a: str, b: str) -> bool:
    return a.strip() == b.strip()


def record(place: str, box: str) -> dict | None:
    """What is known of the text in this box; None = he changed it himself, or it was not dictated."""
    w = _now.get(place)
    return w if w and box.strip() and same(w["shown"], box) else None


def going(place: str, talk: str, box: str) -> dict | None:
    """The pieces a new one may belong to."""
    w = record(place, box)
    return w if w and not w["closed"] and w["talk"] == talk and time.monotonic() - w["at"] < GAP else None


def prompt(place: str, talk: str) -> str:
    """The words before the pause: with them in mind the listener goes on with the sentence instead of beginning one."""
    w = _now.get(place)
    if not w or w["closed"] or w["talk"] != talk or time.monotonic() - w["at"] > GAP:
        return ""
    return " ".join(w["raws"])[-200:].partition(" ")[2].rstrip(" .\u2026") if sum(map(len, w["raws"])) > 200 else " ".join(w["raws"]).rstrip(" .\u2026")


def close(place: str, box: str, asis: str = "") -> dict:
    """An order changed the text, or it can not go on: from here a new piece stands alone. asis: the whole text as he said it."""
    old = _now.get(place) or {}
    w = _now[place] = {"talk": "", "sounds": [], "raws": [], "heard_base": (old.get("heard_base", []) + old.get("heard", []))[-1500:] if box.strip() else [], "heard": [], "base": box, "shown": box, "asis_base": asis or box, "asis": asis or box, "at": time.monotonic(), "closed": True, "wait": False, "last": ""}
    return w


def add(place: str, talk: str, box: str, sound: bytes | None, raw: str, shown: str, asis: str, last: str = "", still: float = 0.0, open_: bool = True, words=(), own: str = "") -> dict:
    """One more piece. box: as it stood before it, shown: as it stands now. asis(what stood there as he said it) -> with this piece. still: seconds of silence at its end. words: how sure the listener was of each (core/doubts.py)."""
    pcm = array("h")
    if sound and open_:
        try:
            pcm = my_voice.read(sound)
        except ValueError:
            open_ = False
        if still > KEEP:
            pcm = pcm[:max(RATE // 2, len(pcm) - int((still - KEEP) * RATE))]
    w, before = going(place, talk, box), record(place, box)
    if not w or not open_ or seconds(w) + len(pcm) / RATE > MOST:
        goes = bool(w)                                # it was only too long for one go: the sentence may go on all the same
        w = {**close(place, box, before["asis"] if before else own if box.strip() else ""), "talk": talk, "closed": False, "goes": goes}
        _now[place] = w
    w["sounds"].append(pcm)
    w["raws"].append(raw)
    w["heard"] = w["heard"] + list(words)
    w.update(shown=shown, asis=asis(w["asis"]), last=last, at=time.monotonic(), wait=open_ and len(w["sounds"]) > 1, closed=not open_ or not pcm or bool(SAID_END.search(raw)))
    return w


def seconds(w: dict) -> float:
    return sum(map(len, w["sounds"])) / RATE


def whole(w: dict) -> bytes:
    out = array("h")
    for s in w["sounds"]:
        out.extend(s)
    return my_voice.write(out)


def fits(raw: str, w: dict) -> bool:
    """The second listening must hold about as many words as the pieces together: else it swallowed something or made something up, and the quick text stays."""
    n, all_ = len(raw.split()), sum(len(r.split()) for r in w["raws"])
    return all_ * .7 - 2 <= n <= all_ * 1.3 + 3


def tail(text: str, last: str) -> str:
    """Which part of the new text is the last piece, for "scratch that"."""
    words, piece = list(re.finditer(r"\S+", text)), [re.sub(r"\W", "", x).lower() for x in last.split()]
    if not words or not piece:
        return ""
    bare = [re.sub(r"\W", "", m[0]).lower() for m in words]
    at = max(0, len(words) - len(piece))
    near = [n for n in range(max(0, at - 4), min(len(words), at + 5)) if bare[n] == piece[0]]
    return text[words[min(near, key=lambda n: abs(n - at)) if near else at].start():]
