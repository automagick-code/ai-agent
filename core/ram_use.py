"""What fills the main memory (his question 12-29 21:31: 29.3 GB after a while). Only looks. For the model's program: what is its own, and what Windows only keeps because it was read from the file.
A model that is read from the drive as needed (mmap) counts every page it once read as "in use", until Windows needs the room. "file" is that part."""
from __future__ import annotations

import ctypes
import json
import os
import time

from . import hardware


class _Counters(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong), *((n, ctypes.c_size_t) for n in ("peak", "working", "a", "b", "c", "d", "page", "page_peak", "private", "private_working")), ("shared", ctypes.c_ulonglong)]


def _rows() -> list[dict]:
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = ctypes.c_void_p, [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_void_p]
    k.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    ids, got, out = (ctypes.c_ulong * 8192)(), ctypes.c_ulong(), []
    k.GetProcessTimes.argtypes = [ctypes.c_void_p, *[ctypes.c_void_p] * 4]
    k.K32EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(got))
    for pid in ids[:got.value // 4]:
        if not pid or not (h := k.OpenProcess(0x1000, 0, pid)):      # only to ask
            continue
        try:
            name, size, c, t = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024), _Counters(), [ctypes.c_ulonglong() for _ in range(4)]
            c.size = ctypes.sizeof(c)
            if k.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(size)) and k.K32GetProcessMemoryInfo(h, ctypes.byref(c), c.size):
                out.append({"name": os.path.basename(name.value).lower(), "working": c.working, "own": c.private_working, "asked": c.private,
                            "since": t[0].value / 1e7 - 11644473600 if k.GetProcessTimes(h, *map(ctypes.byref, t)) else 0})
        finally:
            k.CloseHandle(h)
    return out


def _day(at) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at)) if at else ""


def _boot() -> float:
    k = ctypes.windll.kernel32
    k.GetTickCount64.restype = ctypes.c_ulonglong
    return time.time() - k.GetTickCount64() / 1000


def look(rows: list[dict] | None = None) -> dict:
    """In GB. {used, all, model: [{working, own, file, asked}], others: the sum of what is their own}"""
    rows = _rows() if rows is None else rows
    ram, gb = hardware._ram() or (0, 0), lambda n: round(n / 2**30, 1)
    model = [{"working": gb(r["working"]), "own": gb(r["own"]), "file": gb(max(0, r["working"] - r["own"])), "asked": gb(r["asked"]), "since": _day(r.get("since"))} for r in rows if r["name"].startswith("llama-server")]
    return {"at": _day(time.time()), "pc_since": _day(_boot()) if os.name == "nt" else "", "symphony_since": sorted(_day(r.get("since")) for r in rows if r["name"] in ("python.exe", "pythonw.exe")), "used": round(ram[0], 1), "all": round(ram[1], 1), "model": model, "others": gb(sum(r["own"] for r in rows if not r["name"].startswith("llama-server")))}


def record(file, minutes: int, sleep=time.sleep) -> None:
    """A line each minute, for so long: does it go down again by itself?"""
    for _ in range(max(1, min(minutes, 1440))):
        try:
            got = look()
            with open(file, "a", encoding="utf-8") as f:
                f.write(json.dumps({k: got[k] for k in ("at", "used", "model", "others")}) + "\n")
        except OSError:
            pass
        sleep(60)
