"""The numbers in the bar at the top: graphics card, processor, main memory. Read only while a page asks for them (the bar once held fixed text and nobody noticed, 12-26)."""
from __future__ import annotations

import ctypes
import os
import threading
import time

from . import vram

FRESH = 2.5                                           # seconds a reading counts
_lock, _last = threading.Lock(), {"at": 0.0, "now": {}, "cpu": None}


def _cpu_times() -> tuple[int, int] | None:
    """(busy, all) since the start of the PC."""
    if os.name == "nt":
        idle, kernel, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        whole = kernel.value + user.value             # the kernel's time holds the idle time
        return whole - idle.value, whole
    try:
        with open("/proc/stat", encoding="ascii") as f:
            rows = [int(x) for x in f.readline().split()[1:9]]
        return sum(rows) - rows[3] - rows[4], sum(rows)
    except (OSError, ValueError, IndexError):
        return None


class _Memory(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong), *((n, ctypes.c_ulonglong) for n in ("total", "free", "page", "page_free", "virtual", "virtual_free", "more"))]


def _ram() -> tuple[float, float] | None:
    """(used, all) in GB."""
    if os.name == "nt":
        m = _Memory()
        m.size = ctypes.sizeof(m)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        return (m.total - m.free) / 2**30, m.total / 2**30
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            rows = {ln.split(":")[0]: int(ln.split()[1]) for ln in f}
        return (rows["MemTotal"] - rows["MemAvailable"]) / 2**20, rows["MemTotal"] / 2**20
    except (OSError, ValueError, KeyError, IndexError):
        return None


def _card() -> dict | None:
    cards = [c for c in vram.read() if c["total"]]
    c = max(cards, key=lambda c: c["total"]) if cards else None
    return {"used": round((c["used"] or 0) / 1024, 1), "total": round(c["total"] / 1024), "load": c["load"]} if c else None


def read(gpu=None) -> dict:
    """{gpu: {used, total, load}, cpu, ram: {used, total}}; what can not be read is None."""
    with _lock:
        if time.monotonic() - _last["at"] < FRESH:
            return _last["now"]
        card, cpu, before = None, _cpu_times(), _last["cpu"]
        try:
            card = (gpu or _card)()
        except Exception:                             # no NVIDIA card, or its program is not there
            pass
        ram = _ram()
        now = {"gpu": card, "cpu": round(100 * (cpu[0] - before[0]) / (cpu[1] - before[1])) if cpu and before and cpu[1] > before[1] else None,
               "ram": {"used": round(ram[0], 1), "total": round(ram[1])} if ram else None}
        _last.update(at=time.monotonic(), now=now, cpu=cpu)
        return now
