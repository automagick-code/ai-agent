"""A link he clicked opens in his browser, and the browser comes to the front (his word 12-29 21:30: it opened behind). Windows lets only the program he works with do that, and what opens the link is Symphony's program without a window.
Only for his own click (web/api_open.py). The model's pages go another way (core/browse.py) and stay behind, unless he set them to "In front": then `soon` (his word 12-31 19:11)."""
from __future__ import annotations

import logging
import os
import re
import threading
import time


def _asked() -> str:
    """Windows' own answer to "what opens https"; the place in the registry has changed with Windows 11."""
    import ctypes
    size = ctypes.c_ulong(1000)
    text = ctypes.create_unicode_buffer(size.value)
    return exe(f'"{text.value}"') if ctypes.windll.shlwapi.AssocQueryStringW(0, 2, "https", "open", text, ctypes.byref(size)) == 0 and text.value else ""


def usual() -> str:
    """The program file of the browser Windows has set as usual, "" = not known."""
    import winreg
    try:
        if (told := _asked()) and told != "openwith.exe":
            return told
    except (OSError, AttributeError):
        pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k:
            kind = winreg.QueryValueEx(k, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, kind + r"\shell\open\command") as k:
            return exe(winreg.QueryValueEx(k, "")[0])
    except OSError:
        return ""


def exe(command: str) -> str:
    m = re.match(r'\s*"([^"]+)"|\s*(\S+\.exe)', str(command), re.I)
    return (m[1] or m[2]).replace("/", "\\").rsplit("\\", 1)[-1].lower() if m else ""


def its(d, program: str) -> list[dict]:
    """The windows of that browser, the front one first. Symphony's own window is one of Edge: never that one."""
    return [w for w in d.windows() if not w["title"].startswith("Symphony") and d.program(w["id"]).replace("/", "\\").rsplit("\\", 1)[-1].lower() == program]


def after(d, program: str, before: list[dict], was: int, most: float = 6, sleep=time.sleep, say=lambda text: None) -> bool:
    """Waits until the page is there: a window that is new or has another title. Shows nothing which one it was: the front one of the browser after 2 seconds.
    It leaves him alone only when he is in a window of a third program that stays: until 12-30 any window that came up for a blink ended it (his word 21:16: the browser still stayed behind)."""
    old, waited, other, tries = {w["id"]: w["title"] for w in before}, 0.0, 0.0, 0
    while waited < most:
        now, rows = d.active(), its(d, program)
        if now in [w["id"] for w in rows]:
            say("it came by itself")
            return True
        known = {w["id"] for w in d.windows()}
        other = other + 0.15 if was and now != was and now in known else 0.0
        if other > 1:
            say("he went to another window")
            return False
        hit = next((w for w in rows if old.get(w["id"]) != w["title"]), None) or (rows[0] if rows and waited >= 2 else None)
        if hit and tries < 4:
            tries += 1
            if d.focus(hit["id"]):
                say("brought to the front")
                return True
        sleep(0.15)
        waited += 0.15
    say(f"it stayed behind: {len(rows)} windows of {program}")
    return False


def allow(d) -> None:
    """BEFORE the link is opened. Windows lets a program come to the front by itself when the one that starts it may do so; a touch of Alt with a key that does nothing makes us that one, and the right is handed on to the browser."""
    import ctypes
    for key, down in ((18, True), (0xE8, True), (0xE8, False), (18, False)):      # as in desktop.focus, which works for the kept window
        d.key(key, down)
    ctypes.windll.user32.AllowSetForegroundWindow(-1)


def named(browser: str) -> str:
    """The program of the browser the extension sits in, by the name it gives itself; "" = the usual one."""
    return next((p for word, p in (("brave", "brave.exe"), ("edge", "msedge.exe"), ("opera", "opera.exe"), ("vivaldi", "vivaldi.exe"), ("chrome", "chrome.exe")) if word in str(browser).lower()), "")


def soon(browser: str = "", log=logging.getLogger("web")) -> None:
    """The model is about to open its first page and he wants to see it in front. Beside the work: nothing waits for it, and nothing breaks when it does not work."""
    if was := ready(named(browser)):
        def work():
            try:
                after(*was, most=12, say=lambda text: log.info("its page, set to come to the front: %s", text))
            except (OSError, ValueError, AttributeError) as exc:
                log.info("its page, set to come to the front: %s", exc)
        threading.Thread(target=work, daemon=True).start()


def ready(program: str = ""):
    """Before the link is opened: what is there now. Gives the second half, or None where it can not be done."""
    if os.name != "nt":
        return None
    try:
        from . import desktop
        d, program = desktop.Desktop(), program or usual()
        if not program:
            return None
        was = d.active()
        allow(d)
        return d, program, its(d, program), was
    except (OSError, ValueError, AttributeError):
        return None
