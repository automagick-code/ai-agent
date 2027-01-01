"""WHAT STANDS AROUND THE CURSOR in the program in front (his word 01-01 09:18: he clicks somewhere, talks, and the words stick to what is there). Windows is asked as a screen reader does it (UI Automation, text pattern). Read only, a few letters, nothing is kept.
Some programs do not answer, or slowly: then None, and the dictation goes on as if nobody had asked."""
from __future__ import annotations

import ctypes
import os
import re
import threading

from . import said_aloud, uia

WAIT, BEFORE, AFTER = .35, 40, 3                      # seconds at most; letters before and behind
TEXT = (10014, "{32eba289-3583-42c9-9c59-3b6d9a1e9b6a}")
START, END = 0, 1


def around(ask=None) -> dict | None:
    """{"before", "after", "marked"}: the letters beside the cursor, and whether something is marked. None = not known."""
    if ask is None:
        if os.name != "nt":
            return None
        ask = _ask
    got: list = []

    def work():
        try:
            got.append(ask())
        except Exception:                             # noqa: BLE001  a program that answers badly must not stop the dictation
            got.append(None)
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(WAIT)
    return got[0] if got else None


def _ask() -> dict | None:
    ole, oleaut, p, holds = ctypes.WinDLL("ole32"), ctypes.WinDLL("oleaut32"), ctypes.c_void_p, []
    ole.CoCreateInstance.argtypes = [p, p, ctypes.c_uint32, p, p]
    ole.CoCreateInstance.restype = ctypes.c_long
    begun = ole.CoInitializeEx(None, 0) >= 0
    guid = lambda text: (g := uia._Guid(), ole.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g)))[0]      # noqa: E731

    def got(this, place, *args, types=()):
        x = p()
        if uia._call(this, place, *args, ctypes.byref(x), types=(*types, p)) < 0 or not x.value:
            raise ValueError("no answer")
        holds.append(x.value)
        return x.value

    def words(piece, most: int) -> str:
        x = p()
        if uia._call(piece, 12, most, ctypes.byref(x), types=(ctypes.c_int, p)) < 0 or not x.value:
            return ""
        try:
            return ctypes.wstring_at(x.value)
        finally:
            oleaut.SysFreeString(x)

    def beside(mark, end: int, move: int) -> str:
        """The piece from the cursor outwards: its inner end is put on the cursor, the outer one moves away."""
        piece, moved = got(mark, 3), ctypes.c_int()
        uia._call(piece, 15, 1 - end, mark, end, types=(ctypes.c_int, p, ctypes.c_int))
        uia._call(piece, 14, end, 0, move, ctypes.byref(moved), types=(ctypes.c_int, ctypes.c_int, ctypes.c_int, p))
        return words(piece, abs(move))
    try:
        root = p()
        if ole.CoCreateInstance(ctypes.byref(guid("{ff48dba4-60ef-4201-aa87-54103eef594e}")), None, 1, ctypes.byref(guid("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")), ctypes.byref(root)) < 0:
            return None
        holds.append(root.value)
        element = got(root.value, 8)                  # the box that has the keyboard
        if uia._ask(element, uia.PASSWORD, oleaut):
            return None
        text = got(element, 14, TEXT[0], ctypes.byref(guid(TEXT[1])), types=(ctypes.c_int, p))
        marks, count = got(text, 5), ctypes.c_int()
        uia._call(marks, 3, ctypes.byref(count), types=(p,))
        if count.value < 1:
            return None
        mark = got(marks, 4, 0, types=(ctypes.c_int,))
        return {"before": beside(mark, START, -BEFORE), "after": beside(mark, END, AFTER), "marked": bool(words(mark, 4))}
    finally:
        for x in reversed(holds):
            uia._free(x)
        if begun:
            ole.CoUninitialize()


def lead(at: dict) -> dict:
    """How the first words go on from what stands before the cursor: {"space", "case": "low", "up" or ""}."""
    before = at["before"].replace("\r", "\n")
    line = before.rsplit("\n", 1)[-1]                 # a new line begins anew
    bare = line.rstrip()
    opens = line.endswith(("(", "[", "{", "/", "\\", "@", "#", "\u201c", "\u2018")) or line.endswith('"') and line.count('"') % 2 == 1
    end = re.search(r"[.?!:\u2026][\"')\u201d\u2019]*$", bare)
    return {"space": bool(line) and not line[-1].isspace() and not opens, "case": "" if not bare else "up" if end else "low"}


def tail(at: dict) -> bool:
    """Does a blank belong behind the new words? Only in the middle of a text: in an empty box some programs name their gray hint as what stands there."""
    return bool(at["before"].strip()) and at["after"][:1].isalnum()


def fit(box: str, how: dict) -> str:
    """box, made to go on from there. The same box again gives the same answer, so that the better text after a pause fits too."""
    text = box.lstrip(" ")
    if how["case"] == "low":
        text = re.sub(r"^[\w']+", lambda m: said_aloud.low(m[0]), text)
    elif how["case"] == "up":
        text = text[:1].upper() + text[1:]
    return (" " if how["space"] and text and text[0] not in "\n,.;:?!)" else "") + text
