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


def _types_here(app) -> bool:
    """Is his Ctrl+V to type now? Only text, and where he set it (typist.paste)."""
    import ctypes
    from . import desktop, his_browser, manner
    opt = options.Options(app.settings.load())
    if opt("typist.paste") == "off" or not ctypes.WinDLL("user32").IsClipboardFormatAvailable(13):      # 13 = text
        return False
    if opt("typist.paste") == "all":
        return True
    desk = desktop.Desktop()
    program, host = str(desk.program(desk.active()) or ""), ""
    web = his_browser.is_browser(program)
    if web:
        host = front_site()
    return manner.of(app.base, program, host, web).get("type", "quick") != "quick"


_front = [0.0, ""]


def front_site() -> str:
    """The website he has in front of him, "" = none, or no extension. Remembered for two seconds: while he dictates it is asked again and again."""
    from . import bridge, site_rules
    if time.time() - _front[0] > 2:
        try:
            host = site_rules.host(str((bridge.call("front", 2) or {}).get("url") or ""))
        except Exception:                             # then only what is set for the browser counts
            host = ""
        _front[:] = [time.time(), host]
    return _front[1]


def _paste(user) -> None:
    """The real Ctrl+V, for the key was taken away from the program."""
    from . import desktop
    user.UnregisterHotKey(None, 2)
    desk, held = desktop.Desktop(), user.GetAsyncKeyState(17) & 0x8000
    try:
        for code, down in [*([] if held else [(17, True)]), (0x56, True), (0x56, False), *([] if held else [(17, False)])]:
            desk.key(code, down)
        time.sleep(.05)                               # until Windows has handed it on
    finally:
        user.RegisterHotKey(None, 2, MODS["ctrl"] | 0x4000, 0x56)


def _ctrl_v(app, user) -> None:
    try:
        types = _types_here(app)
    except Exception as exc:                          # whatever happens: his paste must work
        log.warning("Ctrl+V: %s", exc)
        types = False
    if types:
        threading.Thread(target=_pressed, args=(app, True), daemon=True).start()
    else:
        try:
            _paste(user)
        except (OSError, ValueError) as exc:
            log.warning("Ctrl+V: %s", exc)


def _pressed(app, sure: bool = False) -> None:
    from . import clipboard, desktop, his_browser, manner
    if _state["typing"]:
        _state["stop"] = True
        return
    _state.update(typing=True, stop=False)
    try:
        desk, opt = desktop.Desktop(), options.Options(app.settings.load())
        program = str(desk.program(desk.active()) or "")
        web = his_browser.is_browser(program)
        own = manner.of(app.base, program, front_site() if web else "", web)
        if not sure and opt("typist.where") == "listed" and own.get("type", "quick") == "quick":
            return
        each, style, enter = usual(opt, own)
        time.sleep(float(opt("typist.wait")))
        write(desk, clipboard.paste(), each, lambda: any(desk.u.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92)), style=style, enter=enter)
    except (ValueError, OSError) as exc:
        log.warning("typing the clipboard: %s", exc)
    finally:
        _state["typing"] = False


def _listen(app, mods: int, code: int, ready: threading.Event, paste: bool = False) -> None:
    import ctypes
    from ctypes import wintypes
    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32")
    _state["id"] = kernel.GetCurrentThreadId()
    taken = bool(code) and not user.RegisterHotKey(None, 1, mods | 0x4000, code)      # 0x4000: holding the keys down does not repeat
    paste = paste and bool(user.RegisterHotKey(None, 2, MODS["ctrl"] | 0x4000, 0x56))
    if taken:
        _state["said"] = "Another program has these keys. Choose others."
        if not paste:
            _state.update(thread=None, id=0)
            return ready.set()
    ready.set()
    message = wintypes.MSG()
    while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == 0x0312 and message.wParam == 2:
            _ctrl_v(app, user)
        elif message.message == 0x0312:
            threading.Thread(target=_pressed, args=(app,), daemon=True).start()
    user.UnregisterHotKey(None, 1)
    user.UnregisterHotKey(None, 2)


def follow(app) -> str:
    """Fits it to the settings: at the start of the app and after each change of them. "" = fine, else what is wrong."""
    opt = options.Options(app.settings.load())
    want = str(opt("typist.keys")).lower().replace(" ", "") if opt("typist.on") is True and not which_copy.workshop(app.base) else ""
    paste = opt("typist.paste") != "off" and not which_copy.workshop(app.base)
    want += "|paste" if paste else ""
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
        mods, code = parse(want.removesuffix("|paste")) if want != "|paste" else (0, 0)
    except ValueError as exc:
        _state["said"] = str(exc)
        return _state["said"]
    if os.name != "nt":
        _state["said"] = "Only on Windows."
        return _state["said"]
    ready = threading.Event()
    _state["thread"] = threading.Thread(target=_listen, args=(app, mods, code, ready, paste), daemon=True)
    _state["thread"].start()
    ready.wait(3)
    return _state["said"]
