"""WHEN TESTS MAY RUN BY THEMSELVES (his word, 12-29: "if I'm using it, it shouldn't be doing junk in the background"). One rule for both copies: web/keep_testing.py (workshop) and web/idle_tests.py (his copy, the model race too).
Only while nobody touched mouse or keyboard and nobody used the model or dictated for a while, and while no other program keeps the PC busy. Day or night; only at night is a choice. All of it can be set: group "idle" in core/options.py."""
from __future__ import annotations

import os
import time

from . import hardware
from .options import Options

CALM = 300                                            # seconds the PC has to have been quiet after other work
_load = {"at": 0.0, "skip": 0}                        # when another program last kept the PC busy; so many looks do not count, because the end of a test is still in them


def untouched() -> float:
    """Seconds since mouse or keyboard were touched, in any program."""
    if os.name != "nt":
        return 1e9
    import ctypes
    info = (ctypes.c_uint32 * 2)(8, 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info[1]) & 0xFFFFFFFF) / 1000


def in_hours(opt, now: float | None = None) -> bool:
    if opt("idle.when") != "night":
        return True
    begin, end, hour = int(opt("idle.from")), int(opt("idle.to")), time.localtime(now).tm_hour
    return begin == end or (begin <= hour < end if begin < end else hour >= begin or hour < end)


def hours(opt) -> str:
    return f"{int(opt('idle.from'))}:00 to {int(opt('idle.to'))}:00"


def look(app, testing: bool, read=hardware.read) -> None:
    """Every few seconds: does something else work on this PC (a game, a video being made, a build)? While a test runs its own load covers all."""
    if testing:
        _load["skip"] = 2
        return
    most = int(Options(app.settings.load())("idle.busy"))
    if most >= 100 or untouched() < 60:               # he is here: no test begins anyway, so nothing has to be measured
        return
    now = read()
    if _load["skip"]:
        _load["skip"] -= 1
    elif max(now.get("cpu") or 0, (now.get("gpu") or {}).get("load") or 0) > most:
        _load["at"] = time.time()


def why_not(app, used: float, idle: float | None = None) -> str:
    """"" = the PC is free for tests. used: when he used the model or dictated last (time.time())."""
    opt = Options(app.settings.load())
    if min(untouched() if idle is None else idle, time.time() - used) < int(opt("idle.rest")) * 60:
        return "you are here"
    if time.time() - _load["at"] < CALM:
        return "another program keeps the PC busy"
    return "" if in_hours(opt) else f"it is not night yet ({hours(opt)})"
