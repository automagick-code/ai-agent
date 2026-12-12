"""Windows: ties llama-server to this app, so it cannot stay behind holding memory if the app dies."""
from __future__ import annotations

import os

_job = None
KILL_ON_CLOSE = 0x2000
EXTENDED_LIMITS = 9


def attach(process) -> bool:
    """True if the process will now be ended together with this app. Never raises."""
    global _job
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes as w

        class Basic(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD),
                        ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", w.DWORD),
                        ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("mem", ctypes.c_size_t * 4)]

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = w.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        if _job is None:
            job = k.CreateJobObjectW(None, None)
            info = Extended()
            info.basic.LimitFlags = KILL_ON_CLOSE
            if not job or not k.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info)):
                return False
            _job = job        # kept open on purpose: Windows closes it when the app ends
        return bool(k.AssignProcessToJobObject(_job, int(process._handle)))
    except Exception:
        return False
