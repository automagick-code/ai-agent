"""The icon by the clock (his plan I, 12-26). With it on, closing the window does not end the app: timed jobs and long work go on, a click brings the window back, a right click has "Quit". Off as it comes.
Only Windows' own functions, no library. The window it needs is never shown."""
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

from . import options, which_copy

log = logging.getLogger(__name__)
_here = {"on": False, "stop": None}
CALL, DESTROY, CLOSE, LEFT, RIGHT = 0x8001, 0x2, 0x10, 0x202, 0x205


def wanted(app) -> bool:
    return options.Options(app.settings.load())("app.tray") is True


def on() -> bool:
    """It stands there: only then the app may stay without a window."""
    return _here["on"]


def _run(name: str, ico: str, opened, quit_) -> None:
    import ctypes
    from ctypes import wintypes as w
    user, shell, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("shell32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    result, pointer = ctypes.c_ssize_t, ctypes.c_void_p
    proc_type = ctypes.WINFUNCTYPE(result, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class Class(ctypes.Structure):
        _fields_ = [("style", w.UINT), ("proc", proc_type), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", w.HINSTANCE), ("icon", w.HICON), ("cursor", w.HANDLE), ("brush", w.HBRUSH), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

    class Data(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("win", w.HWND), ("id", w.UINT), ("flags", w.UINT), ("call", w.UINT), ("icon", w.HICON), ("tip", w.WCHAR * 128), ("state", w.DWORD), ("mask", w.DWORD), ("info", w.WCHAR * 256),
                    ("version", w.UINT), ("title", w.WCHAR * 64), ("more", w.DWORD), ("guid", ctypes.c_byte * 16), ("balloon", w.HICON)]
    for fn, back, args in ((kernel.GetModuleHandleW, w.HMODULE, [w.LPCWSTR]), (user.DefWindowProcW, result, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]), (user.LoadImageW, w.HANDLE, [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]),
                           (user.CreateWindowExW, w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, pointer]), (user.CreatePopupMenu, w.HMENU, []), (user.AppendMenuW, w.BOOL, [w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR]),
                           (user.TrackPopupMenu, ctypes.c_int, [w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, pointer]), (user.DestroyMenu, w.BOOL, [w.HMENU]), (user.PostMessageW, w.BOOL, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]),
                           (user.SetForegroundWindow, w.BOOL, [w.HWND]), (user.DestroyWindow, w.BOOL, [w.HWND]), (user.UnregisterClassW, w.BOOL, [w.LPCWSTR, w.HINSTANCE]), (shell.Shell_NotifyIconW, w.BOOL, [w.DWORD, pointer])):
        fn.restype, fn.argtypes = back, args
    data, again = Data(), user.RegisterWindowMessageW("TaskbarCreated")

    def menu(window) -> None:
        m, at = user.CreatePopupMenu(), w.POINT()
        user.AppendMenuW(m, 0, 1, f"Open {name}")
        user.AppendMenuW(m, 0, 2, "Quit")
        user.GetCursorPos(ctypes.byref(at))
        user.SetForegroundWindow(window)
        picked = user.TrackPopupMenu(m, 0x0180, at.x, at.y, 0, window, None)      # gives the number back, sends no message
        user.DestroyMenu(m)
        if picked:
            threading.Thread(target=opened if picked == 1 else quit_, daemon=True).start()

    def proc(window, message, a, b):
        try:
            if message == CALL and b == LEFT:
                threading.Thread(target=opened, daemon=True).start()
            elif message == CALL and b == RIGHT:
                menu(window)
            elif message == again:                    # Windows' own bar began anew
                shell.Shell_NotifyIconW(0, ctypes.byref(data))
            elif message == CLOSE:
                user.DestroyWindow(window)
            elif message == DESTROY:
                user.PostQuitMessage(0)
            else:
                return user.DefWindowProcW(window, message, a, b)
        except Exception:
            log.exception("the icon by the clock")
        return 0
    keep, inst = proc_type(proc), kernel.GetModuleHandleW(None)
    kind = Class(0, keep, 0, 0, inst, None, None, None, None, f"{name} tray")
    user.RegisterClassW(ctypes.byref(kind))
    window = user.CreateWindowExW(0, kind.name, name, 0, 0, 0, 0, 0, None, None, inst, None)
    if not window:
        raise OSError(f"no window for the icon (error {ctypes.get_last_error()})")
    data.size, data.win, data.id, data.flags, data.call, data.tip = ctypes.sizeof(Data), window, 1, 7, CALL, name
    data.icon = user.LoadImageW(None, ico, 1, 0, 0, 0x50)      # from the file, in the usual size
    if not shell.Shell_NotifyIconW(0, ctypes.byref(data)):
        user.DestroyWindow(window)
        user.UnregisterClassW(kind.name, inst)
        raise OSError("Windows did not take the icon")
    _here.update(on=True, stop=lambda: user.PostMessageW(window, CLOSE, 0, 0))
    try:
        message = w.MSG()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user.DispatchMessageW(ctypes.byref(message))
    finally:
        _here.update(on=False, stop=None)
        shell.Shell_NotifyIconW(2, ctypes.byref(data))
        user.UnregisterClassW(kind.name, inst)


def loop(app, opened) -> None:
    """Puts it there and takes it away as the switch stands."""
    name = which_copy.title(app.base)
    ico = str(Path(app.base) / "static" / "img" / ("workshop.ico" if which_copy.workshop(app.base) else "yours.ico"))
    rest = 0.0
    while True:
        try:
            if wanted(app) and not on() and time.monotonic() > rest:
                rest = time.monotonic() + 60          # did not work: not again and again
                threading.Thread(target=_guarded, args=[name, ico, opened, lambda: app.shutdown()], daemon=True).start()
            elif on() and not wanted(app) and _here["stop"]:
                _here["stop"]()
                rest = 0.0
        except Exception:
            log.exception("the icon by the clock")
        time.sleep(2)


def _guarded(*args) -> None:
    try:
        _run(*args)
    except Exception:
        log.exception("the icon by the clock")


def start(app, opened) -> None:
    if os.name == "nt":
        threading.Thread(target=loop, args=[app, opened], daemon=True).start()


def leave() -> None:
    """At the end of the app, else a dead icon stays until the mouse goes over it."""
    if _here["stop"]:
        _here["stop"]()
        time.sleep(.3)
