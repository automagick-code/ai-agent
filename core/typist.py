"""TYPE MY CLIPBOARD (his wish, asked again 12-27): he presses the keys (usual Ctrl+Alt+V) and the text of the clipboard is typed letter by letter into the window in front, for places where pasting does not work.
Off as it comes. Esc or pressing the keys again stops it. It is this PC's clipboard; through Moonlight the other PC's clipboard has keys of its own there (Ctrl+Alt+Shift+V).
The model can do it too, in a job flow or when he says so: tool computer, op type, clipboard true and letters true (core/hands.py). What is set apart for a program or his browser (core/manner.py) counts for his key there too.
Windows gives a key to one program only: the workshop never takes it."""
from __future__ import annotations

import logging
import os
import random
import re
import threading
import time

from . import options, which_copy

log = logging.getLogger(__name__)
MODS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}
MOST = 20_000
_state = {"thread": None, "id": 0, "keys": "", "said": "", "typing": False, "stop": False}


def parse(keys: str) -> tuple[int, int]:
    """"ctrl+alt+v" -> (modifiers, key code)."""
    parts = [p.strip().lower() for p in str(keys).split("+") if p.strip()]
    mods, rest = [p for p in parts if p in MODS], [p for p in parts if p not in MODS]
    if len(rest) != 1 or not mods or mods == ["shift"]:
        raise ValueError("Keys look like this: ctrl+alt+v")
    key = rest[0]
    if re.fullmatch(r"[a-z0-9]", key):
        code = ord(key.upper())
    elif m := re.fullmatch(r"f([1-9]|1[0-2])", key):
        code = 111 + int(m[1])
    else:
        raise ValueError("The last key is a letter, a number or F1 to F12.")
    return sum(MODS[m] for m in set(mods)), code


def rest(c: str, each: float, style: str) -> float:
    """Seconds after the letter c. human: uneven, a little longer between words, longer after a sentence; the average stays about the same."""
    if m := re.fullmatch(r"(\d+)-(\d+)", style):      # "40-200": milliseconds, the shortest and the longest
        return random.uniform(*sorted((int(m[1]), int(m[2])))) / 1000
    if style != "human":
        return each * random.uniform(.6, 1.4)
    long = 9 if c in ".!?\n" else 5 if c in ",;:" else 1.6 if c == " " else .55
    return max(each * .2, random.gauss(each * long, each * long * .35))


def style_of(opt) -> str:
    """As rest() wants it."""
    return f"{int(opt('typist.least'))}-{int(opt('typist.most'))}" if opt("typist.style") == "range" else str(opt("typist.style"))


def usual(opt, own: dict) -> tuple[float, str, str]:
    """(seconds for a letter, style, new line) for his key: its own settings, and before them what is set for the program in front."""
    kind = own.get("type", "quick")
    if kind == "quick":
        style = style_of(opt)
    else:
        style = {"person": "human", "range": f"{int(own.get('least', opt('input.least')))}-{int(own.get('most', opt('input.most')))}"}.get(kind, kind)
    speed = own.get("speed") or (opt("typist.speed") if kind == "quick" else opt("input.speed"))
    return 1 / max(1, float(speed)), style, str(own.get("enter") or opt("typist.enter"))


def line(desk, way: str) -> None:
    """A new line: Enter, Shift+Enter or a blank."""
    if way == "space":
        return desk.char(" ")
    if way == "shift":
        desk.key(16, True)
    desk.key(13, True)
    desk.key(13, False)
    if way == "shift":
        desk.key(16, False)


def write(desk, text: str, pause: float, down=lambda: False, sleep=time.sleep, style: str = "even", enter: str = "enter") -> int:
    """Types it. down(): are the keys he pressed still held? Then nothing is typed yet, else Ctrl would go along. Gives the number of letters typed."""
    end = time.monotonic() + 5
    while down():
        if time.monotonic() > end:
            return 0
        sleep(.02)
    window, n = desk.active(), 0
    for c in text.replace("\r\n", "\n").replace("\r", "\n")[:MOST]:
        if desk.escape() or _state["stop"] or desk.active() != window:      # he stopped it, or another window came to the front
            break
        if c == "\n":
            line(desk, enter)
        elif c == "\t":
            desk.key(9, True)
            desk.key(9, False)
        elif c >= " ":
            desk.char(c)
        n += 1
        sleep(rest(c, pause, style))
    return n


def _pressed(app) -> None:
    from . import clipboard, desktop, his_browser, manner
    if _state["typing"]:
        _state["stop"] = True
        return
    _state.update(typing=True, stop=False)
    try:
        desk, opt = desktop.Desktop(), options.Options(app.settings.load())
        program = str(desk.program(desk.active()) or "")
        own = manner.of(app.base, program, browser=his_browser.is_browser(program))
        if opt("typist.where") == "listed" and own.get("type", "quick") == "quick":
            return
        each, style, enter = usual(opt, own)
        time.sleep(float(opt("typist.wait")))
        write(desk, clipboard.paste(), each, lambda: any(desk.u.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92)), style=style, enter=enter)
    except (ValueError, OSError) as exc:
        log.warning("typing the clipboard: %s", exc)
    finally:
        _state["typing"] = False


def _listen(app, mods: int, code: int, ready: threading.Event) -> None:
    import ctypes
    from ctypes import wintypes
    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32")
    _state["id"] = kernel.GetCurrentThreadId()
    if not user.RegisterHotKey(None, 1, mods | 0x4000, code):      # 0x4000: holding the keys down does not repeat
        _state.update(said="Another program has these keys. Choose others.", thread=None, id=0)
        return ready.set()
    ready.set()
    message = wintypes.MSG()
    while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == 0x0312:
            threading.Thread(target=_pressed, args=(app,), daemon=True).start()
    user.UnregisterHotKey(None, 1)


def follow(app) -> str:
    """Fits it to the settings: at the start of the app and after each change of them. "" = fine, else what is wrong."""
    opt = options.Options(app.settings.load())
    want = str(opt("typist.keys")).lower().replace(" ", "") if opt("typist.on") is True and not which_copy.workshop(app.base) else ""
    if want == _state["keys"] and (not want or _state["thread"]):
        return _state["said"] if want else ""
    if _state["thread"] and os.name == "nt":
        import ctypes
        ctypes.WinDLL("user32").PostThreadMessageW(_state["id"], 0x12, 0, 0)
        _state["thread"].join(2)
    _state.update(thread=None, id=0, keys=want, said="")
    if not want:
        return ""
    try:
        mods, code = parse(want)
    except ValueError as exc:
        _state["said"] = str(exc)
        return _state["said"]
    if os.name != "nt":
        _state["said"] = "Only on Windows."
        return _state["said"]
    ready = threading.Event()
    _state["thread"] = threading.Thread(target=_listen, args=(app, mods, code, ready), daemon=True)
    _state["thread"].start()
    ready.wait(3)
    return _state["said"]
