"""WHEN TESTS MAY RUN BY THEMSELVES (his word, 12-29: "if I'm using it, it shouldn't be doing junk in the background"). One rule for both copies: web/keep_testing.py (workshop) and web/idle_tests.py (his copy, the model race too).
Only while nobody touched mouse or keyboard and nobody used the model or dictated for a while, and, as it comes, only at night. All of it can be set: group "idle" in core/options.py."""
from __future__ import annotations

import os
import time

from .options import Options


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


def why_not(app, used: float, idle: float | None = None) -> str:
    """"" = the PC is free for tests. used: when he used the model or dictated last (time.time())."""
    opt = Options(app.settings.load())
    if min(untouched() if idle is None else idle, time.time() - used) < int(opt("idle.rest")) * 60:
        return "you are here"
    return "" if in_hours(opt) else f"it is not night yet ({hours(opt)})"
