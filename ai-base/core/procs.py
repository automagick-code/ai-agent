"""Which programs did a command start, and did one of them open a window? Windows through ctypes, Linux through /proc."""
from __future__ import annotations

import os
import signal
import subprocess
from pathlib import Path

WINDOWS = os.name == "nt"
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _table() -> dict[int, tuple[int, str]]:
    """pid -> (the program that started it, name)."""
    out: dict[int, tuple[int, str]] = {}
    if not WINDOWS:
        for folder in Path("/proc").glob("[0-9]*"):
            try:
                text = (folder / "stat").read_text()
                name, rest = text[text.index("(") + 1:text.rindex(")")], text[text.rindex(")") + 2:].split()
                if rest[0] != "Z":
                    out[int(folder.name)] = (int(rest[3]) if int(rest[3]) != int(folder.name) else int(rest[1]), name)     # the session's first program
            except (OSError, ValueError, IndexError):
                continue
        return out
    import ctypes
    from ctypes import wintypes as w

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("module", w.DWORD),
                    ("threads", w.DWORD), ("parent", w.DWORD), ("base", w.LONG), ("flags", w.DWORD), ("name", w.WCHAR * 260)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = w.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]
    k.CloseHandle.argtypes = [w.HANDLE]
    shot = k.CreateToolhelp32Snapshot(2, 0)
    if not shot or shot == w.HANDLE(-1).value:
        return out
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = k.Process32FirstW(shot, ctypes.byref(entry))
        while more:
            out[entry.pid] = (entry.parent, entry.name)
            more = k.Process32NextW(shot, ctypes.byref(entry))
    finally:
        k.CloseHandle(shot)
    return out


def pids() -> set[int]:
    """Every program running now (to tell later which ones are new)."""
    try:
        return set(_table())
    except Exception:
        return set()


def family(pid: int, before: set[int] | None = None) -> dict[int, str]:
    """The program and everything it started that is still running. before: programs that ran before it started. Windows reuses
    numbers, so a long-gone program's number can be ours, and Windows' own programs (csrss, winlogon) then look like our children (12-18)."""
    try:
        table = _table()
    except Exception:
        return {}
    if before:
        table = {p: v for p, v in table.items() if p == pid or p not in before}
    found, more = ({pid: table[pid][1]} if pid in table else {}), {pid}
    while more:
        more = {p for p, (parent, _n) in table.items() if parent in more and p not in found and p != parent}
        found |= {p: table[p][1] for p in more}
    return {p: n for p, n in found.items() if n.lower() != "conhost.exe"}


def work(pids) -> tuple[float, int]:
    """(seconds of processor time, bytes read and written) of these programs so far. Neither moves = they do nothing."""
    cpu, moved = 0.0, 0
    if not WINDOWS:
        tick = os.sysconf("SC_CLK_TCK")
        for pid in pids:
            try:
                rest = (text := Path(f"/proc/{pid}/stat").read_text())[text.rindex(")") + 2:].split()
                cpu += sum(int(rest[i]) for i in (11, 12, 13, 14)) / tick
                moved += sum(int(line.split()[1]) for line in Path(f"/proc/{pid}/io").read_text().splitlines()[:2])
            except (OSError, ValueError, IndexError):
                continue
        return cpu, moved
    try:
        import ctypes
        from ctypes import wintypes as w
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
        k.CloseHandle.argtypes = [w.HANDLE]
        k.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
        k.GetProcessIoCounters.argtypes = [w.HANDLE, ctypes.c_void_p]
        for pid in pids:
            handle = k.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                continue
            times, counts = [w.FILETIME() for _ in range(4)], (ctypes.c_ulonglong * 6)()
            if k.GetProcessTimes(handle, *map(ctypes.byref, times)):
                cpu += sum((t.dwHighDateTime << 32 | t.dwLowDateTime) / 1e7 for t in times[2:])
            if k.GetProcessIoCounters(handle, ctypes.byref(counts)):
                moved += counts[3] + counts[4] + counts[5]        # bytes read, written, other
            k.CloseHandle(handle)
    except Exception:                                 # not known is not the same as idle: whoever asks must not stop a program for it
        return -1.0, -1
    return cpu, moved


def windows(pids) -> list[str]:
    """The windows these programs show: title, and the text in them when Windows gives it."""
    if not WINDOWS:
        return []
    pids = set(pids)
    try:
        import ctypes
        from ctypes import wintypes as w
        u = ctypes.WinDLL("user32", use_last_error=True)
        callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        u.EnumWindows.argtypes = [callback, w.LPARAM]
        u.EnumChildWindows.argtypes = [w.HWND, callback, w.LPARAM]
        u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        u.IsWindowVisible.argtypes = [w.HWND]
        u.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, ctypes.c_void_p, w.UINT, w.UINT, ctypes.POINTER(ctypes.c_size_t)]
        u.SendMessageTimeoutW.restype = ctypes.c_size_t

        def text(hwnd) -> str:
            room, done = ctypes.create_unicode_buffer(512), ctypes.c_size_t()
            u.SendMessageTimeoutW(hwnd, 0x000D, 512, ctypes.cast(room, ctypes.c_void_p), 2, 200, ctypes.byref(done))      # WM_GETTEXT
            return " ".join(room.value.split())

        tops: list = []

        @callback
        def top(hwnd, _l):
            owner = w.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value in pids and u.IsWindowVisible(hwnd):
                tops.append(hwnd)
            return True

        u.EnumWindows(top, 0)
        out = []
        for hwnd in tops[:5]:
            parts: list[str] = []

            @callback
            def child(inner, _l, parts=parts):
                said = text(inner) if u.IsWindowVisible(inner) and len(parts) < 25 else ""
                if said:
                    parts.append(said)
                return True

            u.EnumChildWindows(hwnd, child, 0)
            out.append((f'"{text(hwnd)}"' + (": " + " | ".join(parts) if parts else ""))[:600])
        return [x for x in out if x != '""']
    except Exception:                       # only a help: never in the way
        return []


def stop(pids) -> None:
    for pid in pids:
        try:
            if WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, creationflags=QUIET, timeout=20)
            else:
                os.kill(pid, signal.SIGKILL)
        except (OSError, subprocess.TimeoutExpired):
            continue
