"""Words while he still talks (his wish 12-27 21:12): about every second the running piece is written down, and what two answers in a row agree on is shown. At the pause the whole piece is written down once more, and what stands there is made right (core/dictate.py put, only as far back as it differs).
The last two words are always held back: they change most, and so an order such as "scratch that" or "talk to the agent" is not typed before it is known to be one."""
from __future__ import annotations

import re

HOLD, LEAST = 2, 3                                    # words held back; so many must be sure before the first ones appear
_now = {"id": "", "base": "", "last": "", "typed": "", "words": 0, "prev": [], "off": False}


def _bare(word: str) -> str:
    return re.sub(r"[^\w']", "", word).lower()


def begin(id_: str, base: str, last: str = "") -> None:
    if _now["id"] != id_:
        _now.update(id=id_, base=base, last=last, typed=base, words=0, prev=[], off=False)


def sure(raw: str) -> str:
    """raw: all that is heard of this piece until now. -> its beginning that counts by now, "" = nothing new."""
    words, prev, n = raw.split(), _now["prev"], 0
    while n < min(len(words), len(prev)) and _bare(words[n]) == _bare(prev[n]):
        n += 1
    _now["prev"], n = words, min(n, len(words) - HOLD)
    if n < LEAST or n <= _now["words"]:
        return ""
    _now["words"] = n
    return " ".join(words[:n])


def end(id_: str, box: str) -> dict:
    """The piece is over. box: what dictate.py says stands there from us. -> {"base", "last"}: from where the whole piece is written; "skip": he clicked in between, so many words stand somewhere already and stay."""
    d = dict(_now)
    _now.update(id="", words=0, prev=[])
    if not id_ or d["id"] != id_ or not d["words"]:
        return {}
    return {"base": d["base"], "last": d["last"], "skip": 0} if box == d["typed"] and box else {"base": box, "last": "", "skip": d["words"]}


def rest(raw: str, skip: int) -> str:
    return " ".join(raw.split()[skip:])


def on(id_: str) -> bool:
    return _now["id"] == id_ and not _now["off"]
