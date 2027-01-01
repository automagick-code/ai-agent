"""DICTATE ANYWHERE (his wish, 12-27 15:42 and 15:55): what he says is typed where his cursor is, in any program. The page listens (static/js/talk.js), web/api_voice.py writes it down, this types it.
- Only into the window that was in front when he finished the sentence. Has he changed it meanwhile, nothing is typed; the text waits in the clipboard.
- Enter is pressed only when he says so ("send it", "press enter"); "new line" is Shift+Enter, because in a chat Enter would send.
- box = what THIS has typed since his last click or key. "Scratch that" and "change X to Y" work on that and on nothing else, so it can never delete what he wrote himself.
A small watcher sees which window is in front and THAT a button or key was pressed. Which key it was is not kept."""
from __future__ import annotations

import os
import threading
import time

from . import caret, dictate_pin, typist

NOWHERE = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")      # the desktop and the bar at the bottom: no text goes there
KEYS = {"enter": 13, "tab": 9, "escape": 27, "space": 32, "backspace": 8, "delete": 46, "left": 37, "up": 38, "right": 39, "down": 40, "home": 36, "end": 35, "page up": 33, "page down": 34, "ctrl": 17, "shift": 16, "alt": 18, **{f"f{n}": 111 + n for n in range(1, 13)}}
TOUCH = (1, 2, 4, 8, 9, 13, 27, *range(33, 41), 46, *range(48, 58), *range(65, 91))      # mouse buttons, and the keys that move the cursor or write
CHORDS = {"line": ((), 35, (16,), 36, (), 8), "box": ((17,), 65, (), 8), "undo": ((17,), 90)}      # End, Shift+Home, Backspace; Ctrl+A, Backspace; Ctrl+Z
ON = 900                                              # seconds: so long a sentence goes on behind the one before, with a blank between them
QUIET = 150                                           # seconds without a word from the page, then the watcher ends
_one = threading.Lock()
_s = {"box": "", "last": "", "seen": [], "touched": False, "typing": False, "until": 0.0, "thread": None, "at": 0.0, "where": 0, "lead": None}


def desk():
    if os.name != "nt":
        raise ValueError("Dictating into other programs works only on Windows.")
    from . import desktop
    return desktop.Desktop()


def look(d, now: float) -> None:
    """One look of the watcher."""
    front, seen, away = d.active(), _s["seen"], dictate_pin.away(d)      # away: he works elsewhere, his clicks there do not touch our text
    if not seen or seen[-1][1] != front:
        seen.append((now, front))
        del seen[:-60]
        if not dictate_pin.on():
            _s["touched"] = True
    # every key is asked each time, else an old press would count later
    if any([d.u.GetAsyncKeyState(k) & 0x8000 for k in TOUCH]) and not _s["typing"] and not away:
        _s["touched"] = True


def watch(on: bool = True) -> None:
    """The page says it every now and then while it listens."""
    if not on:
        _s["until"] = 0.0
        return
    d = desk()
    with _one:
        _s["until"] = time.monotonic() + QUIET
        if _s["thread"] and _s["thread"].is_alive():
            return
        _s.update(seen=[], touched=True)

        def work():
            while time.monotonic() < _s["until"]:
                look(d, time.monotonic())
                time.sleep(.025)
        _s["thread"] = threading.Thread(target=work, daemon=True)
        _s["thread"].start()


def before() -> tuple[str, str]:
    """(what it typed here, the last piece of it). Empty after a click, a key or another window."""
    if _s["touched"]:
        _s.update(box="", last="", touched=False, lead=None)
    return _s["box"], _s["last"]


def front_at(ago: float) -> int:
    """The window that was in front so many seconds ago; 0 = not known."""
    at, found = time.monotonic() - max(0.0, ago), 0
    for when, window in _s["seen"]:
        if when <= at or not found:
            found = window
    return found


def _press(d, code: int) -> None:
    d.key(code, True)
    d.key(code, False)


def _chord(d, name: str) -> None:
    steps = CHORDS[name]
    for held, code in zip(steps[::2], steps[1::2]):
        for k in held:
            d.key(k, True)
        _press(d, code)
        for k in held:
            d.key(k, False)
        time.sleep(.02)


def _keys(d, name: str) -> None:
    """"delete", "delete x3", "ctrl+shift+left x2"."""
    name, _, times = name.partition(" x")
    *held, last = name.split("+")
    held, code = [KEYS[k] for k in held], KEYS.get(last) or ord(last.upper())
    for _ in range(max(1, min(int(times or 1), 200))):
        for k in held:
            d.key(k, True)
        _press(d, code)
        for k in reversed(held):
            d.key(k, False)
        time.sleep(.01)


def _paste(d, text: str) -> None:
    from . import clipboard
    clipboard.copy(text)
    d.key(17, True)
    _press(d, 86)
    d.key(17, False)
    time.sleep(.15)


def put(d, was: str, box: str, last: str = "", key: str = "", ago: float = 0.0, way: str = "letters", newline: str = "shift", copy=None) -> str:
    """Makes `was` (what stands there from us) into `box`, then presses the key. Gives what he is told, "" = all went well."""
    if copy is None:
        from .clipboard import copy
    if dictate_pin.on():
        return dictate_pin.there(d, _s, lambda quick: _put(d, was, box, last, key, 0, "quick" if quick and way != "paste" else way, newline, copy), lambda: copy(box[len(os.path.commonprefix((was, box))):].strip()))
    return _put(d, was, box, last, key, front_at(ago), way, newline, copy)


def _put(d, was: str, box: str, last: str, key: str, meant: int, way: str, newline: str, copy) -> str:
    front = d.active()
    keep = len(os.path.commonprefix((was, box)))
    off, new = len(was) - keep, box[keep:]
    if not front or d.kind(front) in NOWHERE or meant and front != meant:
        if new.strip():
            copy(new.strip())
        why = "No text box is in front." if not front or front == meant or not meant else "Another window came to the front."
        return why + (" What you said is in the clipboard." if new.strip() else " Nothing was done.")
    fresh, blank = bool(new) and not was and key not in CHORDS, False
    if fresh:                                         # he clicked or pressed a key: what stands around the cursor? Not known: a blank when it typed here a moment ago ("lineDelete" was one word, 12-27)
        at = caret.around()
        _s["lead"] = caret.lead(at) if at else {"space": True, "case": ""} if _s["where"] == front and time.monotonic() - _s["at"] < ON else None
        blank = bool(at) and caret.tail(at)
    if _s["lead"] and box:
        box = caret.fit(box, _s["lead"])
        keep = len(os.path.commonprefix((was, box)))
        off, new = len(was) - keep, box[keep:]
    if key in CHORDS:                                 # this very order may take away what he wrote himself: he said the line, or the box
        off, new = 0, ""
    typist._state["stop"] = False
    _s["typing"] = True
    try:
        for _ in range(off):
            if d.active() != front or d.escape():
                _s.update(box="", last="")
                return "Stopped."
            _press(d, 8)
            time.sleep(.004)
        if way == "paste" and new:
            _paste(d, new)
            done = len(new)
        elif way == "quick" and new:
            done = dictate_pin.write(d, new, newline)
        else:
            done = typist.write(d, new, .004, lambda: any([d.u.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92)]), enter=newline) if new else 0
        if done < len(new):
            _s.update(box="", last="")
            copy(new[done:])
            return "Stopped. The rest is in the clipboard."
        if blank:                                     # in the middle of a text: a blank behind the new words, and the cursor back before it
            (_paste if way == "paste" else dictate_pin.write)(d, " ", *(() if way == "paste" else (newline,)))
            _press(d, KEYS["left"])
        if key:
            time.sleep(.12)                           # the program first takes the letters
            if d.active() != front:
                return "Another window came to the front, so the key was not pressed."
            _chord(d, key) if key in CHORDS else _keys(d, key)
        _s.update(box="" if key else box, last="" if key else last, at=time.monotonic(), where=0 if key else front, lead=None if key else _s["lead"])
        time.sleep(.03)                               # the watcher must not take our own last key for his
        return ""
    finally:
        _s["typing"] = False
