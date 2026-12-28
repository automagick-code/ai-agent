"""Windows itself, for core/hands.py: windows, mouse, keys, a picture of the screen, the controls of a window. Only here is Windows touched; the tests use a stand-in with the same functions.
All places are real pixels of the whole desktop (every screen), also when Windows enlarges the display."""
from __future__ import annotations

import ctypes
import os
import struct
import threading
import zlib

KEYS = {"enter": 13, "return": 13, "tab": 9, "esc": 27, "escape": 27, "space": 32, "backspace": 8, "delete": 46, "del": 46, "insert": 45, "home": 36, "end": 35, "pageup": 33, "pagedown": 34,
        "up": 38, "down": 40, "left": 37, "right": 39, "ctrl": 17, "control": 17, "alt": 18, "shift": 16, "win": 91, "menu": 93, "printscreen": 44, **{f"f{n}": 111 + n for n in range(1, 13)},
        **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}, "+": 187, ",": 188, "-": 189, ".": 190, "plus": 187, "minus": 189}
FAR = {33, 34, 35, 36, 37, 38, 39, 40, 45, 46, 91, 93}      # keys Windows calls extended
BUTTONS = {"left": (2, 4), "right": (8, 16), "middle": (32, 64)}

class _Mouse(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("data", ctypes.c_ulong), ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("extra", ctypes.c_void_p)]


class _Key(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("extra", ctypes.c_void_p)]


class _Union(ctypes.Union):
    _fields_ = [("mi", _Mouse), ("ki", _Key)]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _Union)]


class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _Bitmap(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("compression", ctypes.c_uint32),
                ("image", ctypes.c_uint32), ("xppm", ctypes.c_int32), ("yppm", ctypes.c_int32), ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]


def png(width: int, height: int, bgra: bytes) -> bytes:
    """A picture file from the raw pixels Windows gives."""
    rows, step = [], width * 4
    for y in range(height):
        line = bgra[y * step:(y + 1) * step]
        rgb = bytearray(width * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = line[2::4], line[1::4], line[0::4]
        rows.append(b"\0" + bytes(rgb))
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))      # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(b"".join(rows), 6)) + part(b"IEND", b"")


class Desktop:
    def __init__(self) -> None:
        if os.name != "nt":
            raise ValueError("The mouse and the keyboard can only be used on Windows.")
        self.u, self.g = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32")
        handle = ctypes.c_void_p
        for name, back, args in (("GetForegroundWindow", handle, []), ("GetWindowTextW", ctypes.c_int, [handle, ctypes.c_wchar_p, ctypes.c_int]), ("GetWindowRect", ctypes.c_int, [handle, ctypes.c_void_p]),
                                 ("IsWindowVisible", ctypes.c_int, [handle]), ("IsIconic", ctypes.c_int, [handle]), ("ShowWindow", ctypes.c_int, [handle, ctypes.c_int]), ("SetForegroundWindow", ctypes.c_int, [handle]),
                                 ("GetWindowThreadProcessId", ctypes.c_ulong, [handle, ctypes.c_void_p]), ("GetDC", handle, [handle]), ("ReleaseDC", ctypes.c_int, [handle, handle]),
                                 ("SetThreadDpiAwarenessContext", handle, [handle]), ("GetAsyncKeyState", ctypes.c_short, [ctypes.c_int]), ("SendInput", ctypes.c_uint, [ctypes.c_uint, ctypes.c_void_p, ctypes.c_int]),
                                 ("GetAncestor", handle, [handle, ctypes.c_uint]), ("WindowFromPoint", handle, [_Point])):
            f = getattr(self.u, name)
            f.restype, f.argtypes = back, args
        for name, back, args in (("CreateCompatibleDC", handle, [handle]), ("CreateCompatibleBitmap", handle, [handle, ctypes.c_int, ctypes.c_int]), ("SelectObject", handle, [handle, handle]),
                                 ("DeleteObject", ctypes.c_int, [handle]), ("DeleteDC", ctypes.c_int, [handle]), ("SetStretchBltMode", ctypes.c_int, [handle, ctypes.c_int]),
                                 ("StretchBlt", ctypes.c_int, [handle, *[ctypes.c_int] * 4, handle, *[ctypes.c_int] * 4, ctypes.c_ulong]),
                                 ("GetDIBits", ctypes.c_int, [handle, handle, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint])):
            f = getattr(self.g, name)
            f.restype, f.argtypes = back, args

    def real(self) -> None:
        """This thread counts real pixels. Every call comes in a thread of its own, so it is said each time."""
        self.u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))

    # ---------- windows ----------
    def active(self) -> int:
        return self.u.GetForegroundWindow() or 0

    def title(self, id_: int) -> str:
        text = ctypes.create_unicode_buffer(300)
        self.u.GetWindowTextW(id_, text, 300)
        return text.value

    def kind(self, id_: int) -> str:
        """What Windows calls this sort of window ("Shell_TrayWnd" = the bar at the bottom)."""
        text = ctypes.create_unicode_buffer(100)
        self.u.GetClassNameW(id_, text, 100)
        return text.value

    def owner(self, id_: int) -> int:
        """The number of the program a window belongs to."""
        pid = ctypes.c_ulong(0)
        self.u.GetWindowThreadProcessId(id_, ctypes.byref(pid))
        return pid.value

    def program(self, id_: int) -> str:
        """The full path of the program a window belongs to, "" when Windows does not say."""
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype, k.OpenProcess.argtypes = ctypes.c_void_p, [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        k.QueryFullProcessImageNameW.argtypes, k.CloseHandle.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_void_p], [ctypes.c_void_p]
        process = k.OpenProcess(0x1000, 0, self.owner(id_))      # only to ask its name
        if not process:
            return ""
        try:
            text, size = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
            return text.value if k.QueryFullProcessImageNameW(process, 0, text, ctypes.byref(size)) else ""
        finally:
            k.CloseHandle(process)

    def rect(self, id_: int) -> tuple[int, int, int, int]:
        r = _Rect()
        self.u.GetWindowRect(id_, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def windows(self) -> list[dict]:
        """Those a person sees, the front one first."""
        self.real()
        out, kind = [], ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

        def one(id_, _):
            text = self.title(id_)
            if self.u.IsWindowVisible(id_) and text and text != "Program Manager":
                out.append({"id": id_, "title": text, "rect": self.rect(id_), "small": bool(self.u.IsIconic(id_))})
            return 1
        self.u.EnumWindows(kind(one), None)
        return [w for w in out if w["small"] or w["rect"][2] - w["rect"][0] > 40]

    def small_windows(self, wide: int, high: int) -> list[int]:
        """Every window on the screen up to this size, also those without a title (questions of a browser)."""
        self.real()
        out, kind = [], ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

        def one(id_, _):
            if self.u.IsWindowVisible(id_):
                r = self.rect(id_)
                if 60 < r[2] - r[0] <= wide and 40 < r[3] - r[1] <= high:
                    out.append(id_)
            return 1
        self.u.EnumWindows(kind(one), None)
        return out

    def focus(self, id_: int) -> bool:
        if self.u.IsIconic(id_):
            self.u.ShowWindow(id_, 9)
        if self.active() != id_ and not self.u.SetForegroundWindow(id_):
            for other in (True, False):               # Windows lets only the program the user works with do this; a touch of Alt makes us that one. With a key that does nothing beside it, no menu opens
                self.key(18, True)
                if other:
                    self.key(0xE8, True)
                    self.key(0xE8, False)
                self.key(18, False)
                if self.u.SetForegroundWindow(id_):
                    break
        return self.active() == id_

    def under(self, x: int, y: int) -> int:
        """The window at this place."""
        self.real()
        return self.u.GetAncestor(self.u.WindowFromPoint(_Point(x, y)), 2) or 0

    # ---------- mouse and keys ----------
    def _send(self, *inputs) -> None:
        many = (_Input * len(inputs))(*inputs)
        self.idle()                                   # what he did until now is noted before our own input covers it
        sent = self.u.SendInput(len(inputs), ctypes.byref(many), ctypes.sizeof(_Input))
        self.own = self._now()
        if sent != len(inputs):
            raise ValueError("Windows did not take the input: the window in front runs as administrator, or Windows shows a security question. Only the user can work there.")

    def cursor(self) -> tuple[int, int]:
        self.real()
        p = _Point()
        self.u.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def move(self, x: int, y: int) -> None:
        self.real()
        self.idle()
        self.u.SetCursorPos(int(x), int(y))
        self.own = self._now()

    def button(self, name: str, down: bool) -> None:
        self._send(_Input(0, _Union(mi=_Mouse(0, 0, 0, BUTTONS[name][0 if down else 1], 0, None))))

    def wheel(self, steps: int) -> None:
        self._send(_Input(0, _Union(mi=_Mouse(0, 0, (steps * 120) & 0xFFFFFFFF, 0x0800, 0, None))))

    def key(self, code: int, down: bool) -> None:
        flags = (0 if down else 2) | (1 if code in FAR else 0)
        self._send(_Input(1, _Union(ki=_Key(code, self.u.MapVirtualKeyW(code, 0), flags, 0, None))))

    def char(self, text: str) -> None:
        """One letter, whatever keyboard is set. Several = in one go, nothing of his can come in between."""
        data = text.encode("utf-16-le")
        units = [int.from_bytes(data[n:n + 2], "little") for n in range(0, len(data), 2)]
        if units:
            self._send(*[_Input(1, _Union(ki=_Key(0, unit, flag, 0, None))) for unit in units for flag in (4, 6)])

    own = his = None                                  # when this app, and when anybody else, last touched mouse or keyboard (milliseconds of Windows' clock)

    def _now(self) -> int:
        return ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF

    def _last(self) -> int:
        info = (ctypes.c_uint32 * 2)(8, 0)
        self.u.GetLastInputInfo(ctypes.byref(info))
        return info[1]

    def idle(self) -> float:
        """Seconds since somebody ELSE than this app used mouse or keyboard. Windows only knows the last input of all; what comes later than our own is not ours."""
        last, now = self._last(), self._now()
        ours = self.own is not None and ((last - self.own) & 0xFFFFFFFF) - (1 << 32 if (last - self.own) & 0x80000000 else 0) <= 40
        if not ours:
            self.his = last
        return 1e9 if self.his is None else ((now - self.his) & 0xFFFFFFFF) / 1000

    def escape(self) -> bool:
        """Does the user hold Esc?"""
        return bool(self.u.GetAsyncKeyState(27) & 0x8000)

    # ---------- seeing ----------
    def whole(self) -> tuple[int, int, int, int]:
        self.real()
        x, y, w, h = (self.u.GetSystemMetrics(n) for n in (76, 77, 78, 79))
        return x, y, x + w, y + h

    def shot(self, rect: tuple, most: int = 1280) -> bytes:
        """What stands at this part of the desktop, as a PNG, made smaller when it is wide."""
        self.real()
        x, y, w, h = rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]
        k = min(1.0, most / max(w, h, 1))
        nw, nh = max(1, int(w * k)), max(1, int(h * k))
        screen = self.u.GetDC(None)
        there = self.g.CreateCompatibleDC(screen)
        picture = self.g.CreateCompatibleBitmap(screen, nw, nh)
        old = self.g.SelectObject(there, picture)
        try:
            self.g.SetStretchBltMode(there, 4)
            self.g.StretchBlt(there, 0, 0, nw, nh, screen, x, y, w, h, 0x00CC0020)
            head = _Bitmap(ctypes.sizeof(_Bitmap), nw, -nh, 1, 32, 0, 0, 0, 0, 0, 0)
            data = ctypes.create_string_buffer(nw * nh * 4)
            self.g.SelectObject(there, old)
            if not self.g.GetDIBits(there, picture, 0, nh, data, ctypes.byref(head), 0):
                raise ValueError("Windows gave no picture of the screen.")
            return png(nw, nh, data.raw)
        finally:
            self.g.DeleteObject(picture)
            self.g.DeleteDC(there)
            self.u.ReleaseDC(None, screen)

    def act(self, id_: int, control: dict, text: str | None = None) -> bool:
        """Press it, or fill it in, through Windows itself (core/uia.py). On the side: a button that opens a question may not answer until that is closed."""
        from . import uia
        got: list = []

        def work():
            try:
                got.append(uia.act(id_, control, text))
            except (OSError, ValueError) as exc:
                self.trouble = f"{type(exc).__name__}: {exc}"
                got.append(False)
        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(6)
        return got[0] if got else text is None        # still busy after pressing: it was pressed

    def controls(self, id_: int) -> list[dict]:
        """Buttons, fields, lists ... of a window. Some programs (games, own drawings) give none."""
        from . import uia
        self.real()
        try:
            self.trouble = ""
            return uia.controls(id_)
        except (OSError, ValueError) as exc:          # then op see is still there
            self.trouble = f"{type(exc).__name__}: {exc}"
            return []
