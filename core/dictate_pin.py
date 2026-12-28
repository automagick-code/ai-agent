"""One window keeps his words (his wish, 12-27 19:12): he clicks through one program and what he says goes on into another.
Windows gives letters only to the window in front. So it waits until his hands rest for a moment, brings the kept window to the front, types in one go, and gives him back the window he was in: a blink of a fifth of a second.
"Stay here" or the button Pin keeps the window; "unpin", "talk to the agent" or a second click lets it go. Is the window closed, the words wait in the clipboard and he is told."""
from __future__ import annotations

import time

from . import typist

REST = .5                                             # seconds without mouse and keyboard before the windows change
MOST = 20                                             # he types and types: after so long a short gap has to do
_p = {"id": 0, "title": ""}


def on() -> bool:
    return bool(_p["id"])


def name() -> str:
    return _p["title"] if on() else ""


def away(d) -> bool:
    """Does he work in another window than the kept one?"""
    return on() and d.active() != _p["id"]


def _short(title: str) -> str:
    """"Notes - page 3 - Firefox" -> the program's name stands last."""
    return (title.replace("\u2014", "-").replace("\u2013", "-").split(" - ")[-1].strip() or title.strip() or "This window")[:28]


def pin(d, behind: bool = False) -> str:
    """Keeps the window in front; behind: the one he used before it. Gives its name."""
    from . import dictate
    front, take = d.active(), 0
    if not behind:
        take = front
    else:
        there = [w["id"] for w in d.windows() if not w["small"]]
        used = [w for _at, w in reversed(dictate._s["seen"]) if w in there]
        take = next((w for w in used + there if w != front and d.kind(w) not in dictate.NOWHERE), 0)
    if not take or d.kind(take) in dictate.NOWHERE:
        raise ValueError("There is no window to keep. Click into the text box you mean, then say \"stay here\".")
    if take != _p["id"]:
        dictate._s.update(box="", last="", where=0)
    _p.update(id=take, title=_short(d.title(take)))
    return _p["title"]


def drop() -> None:
    from . import dictate
    if on():
        dictate._s["touched"] = True
    _p.update(id=0, title="")


def _held(d) -> bool:
    return any([d.u.GetAsyncKeyState(k) & 0x8000 for k in (1, 2, 4, 16, 17, 18, 91, 92)])


def write(d, text: str, newline: str) -> int:
    """All letters of a line in one go."""
    for n, part in enumerate(text.replace("\r", "").split("\n")):
        if n:
            typist.line(d, newline)
        if part:
            d.char(part.replace("\t", " "))
            time.sleep(min(.12, .02 + len(part) / 4000))
    return len(text)


def there(d, s: dict, put, keep, sleep=time.sleep) -> str:
    """put(quick) -> what it tells him, done in the kept window. keep(): the text into the clipboard. s: the state of core/dictate.py, "typing" = the watcher looks away."""
    if not d.kind(_p["id"]):
        lost = _p["title"]
        drop()
        keep()
        return f"{lost} is closed. What you said is in the clipboard."
    if not away(d):                                   # he is in it himself
        return put(False)
    end = time.monotonic() + MOST
    while (d.idle() < REST or _held(d)) and (time.monotonic() < end or _held(d)) and time.monotonic() < end + 10:
        sleep(.03)
    if not on():
        keep()
        return "The window was let go. What you said is in the clipboard."
    before, kept, s["typing"] = d.active(), _p["id"], True
    try:
        if before == kept:
            return put(False)
        d.focus(kept)
        for _ in range(12):
            if d.active() == kept:
                break
            sleep(.025)
        else:
            keep()
            return f"Windows did not bring {_p['title']} to the front. What you said is in the clipboard."
        sleep(.05)                                    # its text box gets the cursor back
        wrong = put(True)
        sleep(.08)                                    # it takes the letters before it is behind again
        return wrong
    finally:
        s["typing"] = True
        if before and before != kept and d.active() == kept:
            d.focus(before)
        s["typing"] = False
