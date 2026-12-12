"""Delete = send to the Windows Recycle Bin, so a mistake can be undone."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path


def recycle(path: Path) -> str:
    if os.name != "nt":
        keep = path.parent / ".trash"
        keep.mkdir(exist_ok=True)
        shutil.move(str(path), str(keep / f"{time.time_ns()}-{path.name}"))
        return "moved to .trash"
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                    ("pTo", ctypes.c_void_p), ("fFlags", wintypes.WORD), ("aborted", wintypes.BOOL),
                    ("mappings", ctypes.c_void_p), ("title", ctypes.c_void_p)]

    source = ctypes.create_unicode_buffer(str(path) + "\0")        # needs two zeros at the end
    flags = 0x40 | 0x10 | 0x4 | 0x400 | 0x4000   # undo, no confirm, silent, no error box, warn if permanent
    op = Operation(None, 3, ctypes.addressof(source), None, flags, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if code or op.aborted:
        raise OSError(f"Windows could not delete it (code {code}). It may be open in another program.")
    return "sent to the Recycle Bin"
