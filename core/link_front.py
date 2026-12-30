"""A link he clicked opens in his browser, and the browser comes to the front (his word 12-29 21:30: it opened behind). Windows lets only the program he works with do that, and what opens the link is Symphony's program without a window.
Only for his own click (web/api_open.py). The model's pages go another way (core/browse.py) and stay behind."""
from __future__ import annotations

import os
import re
import time


def usual() -> str:
    """The program file of the browser Windows has set as usual, "" = not known."""
    import winreg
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


def after(d, program: str, before: list[dict], was: int, most: float = 6, sleep=time.sleep) -> bool:
    """Waits until the page is there: a window that is new or has another title. Went he to another window meanwhile, it leaves him alone. Shows nothing which one it was: the front one of the browser after 2 seconds."""
    old, waited = {w["id"]: w["title"] for w in before}, 0.0
    while waited < most:
        now = d.active()
        rows = its(d, program)
        if now in [w["id"] for w in rows]:
            return True                               # it came by itself
        if was and now and now != was:
            return False
        hit = next((w for w in rows if old.get(w["id"]) != w["title"]), None) or (rows[0] if rows and waited >= 2 else None)
        if hit:
            return d.focus(hit["id"])
        sleep(0.15)
        waited += 0.15
    return False


def ready():
    """Before the link is opened: what is there now. Gives the second half, or None where it can not be done."""
    if os.name != "nt":
        return None
    try:
        from . import desktop
        d, program = desktop.Desktop(), usual()
        return (d, program, its(d, program), d.active()) if program else None
    except (OSError, ValueError, AttributeError):
        return None
