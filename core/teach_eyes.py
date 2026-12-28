"""What he does on this PC, for a lesson (core/teach.py): Windows is asked here and nowhere else; the tests use a stand-in with the same functions.
Raw input is used, not hooks: Windows then sends a copy of each click and key and waits for nobody, so the PC can not get slower through it. A window nobody sees takes the messages, only while a lesson runs.
All numbers are for 64 bit Windows."""
from __future__ import annotations

import ctypes
import threading
import time

from . import teach_look

P, INT, UINT = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint
DOWN = {1: "left", 4: "right"}
UP = {2: "left", 8: "right"}


class _Device(ctypes.Structure):
    _fields_ = [("page", ctypes.c_ushort), ("usage", ctypes.c_ushort), ("flags", ctypes.c_uint32), ("window", P)]


class _Head(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("size", ctypes.c_uint32), ("device", P), ("w", ctypes.c_size_t)]


class _RawMouse(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_ushort), ("room", ctypes.c_ushort), ("buttons", ctypes.c_ushort), ("data", ctypes.c_short), ("raw", ctypes.c_uint32), ("x", ctypes.c_int32), ("y", ctypes.c_int32), ("extra", ctypes.c_uint32)]


class _RawKey(ctypes.Structure):
    _fields_ = [("scan", ctypes.c_ushort), ("flags", ctypes.c_ushort), ("room", ctypes.c_ushort), ("vk", ctypes.c_ushort), ("message", ctypes.c_uint32), ("extra", ctypes.c_uint32)]


class _Message(ctypes.Structure):
    _fields_ = [("window", P), ("message", UINT), ("w", ctypes.c_size_t), ("l", ctypes.c_ssize_t), ("time", ctypes.c_uint32), ("x", ctypes.c_int32), ("y", ctypes.c_int32), ("private", ctypes.c_uint32)]


class Eyes(teach_look.Look):
    """start(put): put gets {"do": "down" | "up" | "wheel" | "key", "at": time, ...} on a thread of its own. The rest (at, focused, value) is asked by the thread of the lesson."""

    def __init__(self) -> None:
        super().__init__()                            # says so when this is not Windows
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        u = self.r = ctypes.WinDLL("user32", use_last_error=True)      # a copy of its own: what is said about its functions counts only here
        for lib, name, back, args in ((u, "CreateWindowExW", P, [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32, INT, INT, INT, INT, P, P, P, P]), (u, "DestroyWindow", INT, [P]),
                                      (u, "RegisterRawInputDevices", INT, [P, UINT, UINT]), (u, "GetRawInputData", UINT, [P, UINT, P, P, UINT]), (u, "GetMessageW", INT, [P, P, UINT, UINT]),
                                      (u, "DispatchMessageW", ctypes.c_ssize_t, [P]), (u, "PostThreadMessageW", INT, [ctypes.c_uint32, UINT, ctypes.c_size_t, ctypes.c_ssize_t]), (u, "GetKeyState", ctypes.c_short, [INT]),
                                      (u, "GetKeyboardLayout", P, [ctypes.c_uint32]), (u, "GetWindowThreadProcessId", ctypes.c_uint32, [P, P]), (u, "GetSystemMetrics", INT, [INT]), (u, "GetDoubleClickTime", UINT, []),
                                      (u, "ToUnicodeEx", INT, [UINT, UINT, P, P, INT, UINT, P]), (self.k, "GetCurrentThreadId", ctypes.c_uint32, [])):
            f = getattr(lib, name)
            f.restype, f.argtypes = back, args
        self.double, self.thread, self.id, self.down, self.wrong = u.GetDoubleClickTime() / 1000, None, 0, set(), ""

    def start(self, put) -> None:
        ready = threading.Event()
        self.down, self.wrong = set(), ""
        self.thread = threading.Thread(target=self._listen, args=(put, ready), daemon=True)
        self.thread.start()
        ready.wait(5)
        if self.wrong:
            raise ValueError(self.wrong)

    def stop(self) -> None:
        if self.thread and self.thread.is_alive() and self.id:
            self.r.PostThreadMessageW(self.id, 0x12, 0, 0)
            self.thread.join(2)
        self.thread, self.id = None, 0

    def _devices(self, flags: int, window) -> bool:
        many = (_Device * 2)(_Device(1, 2, flags, window), _Device(1, 6, flags, window))      # the mouse and the keyboard
        return bool(self.r.RegisterRawInputDevices(ctypes.byref(many), 2, ctypes.sizeof(_Device)))

    def _listen(self, put, ready: threading.Event) -> None:
        self.desk.real()
        self.id = self.k.GetCurrentThreadId()
        window = self.r.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, P(-3), None, None, None)      # -3: only for messages, never seen
        if not window or not self._devices(0x100, window):      # 0x100: also while another program is in front
            self.wrong = f"Windows does not let Symphony see the mouse and the keyboard (error {ctypes.get_last_error()})."
            if window:
                self.r.DestroyWindow(window)
            return ready.set()
        ready.set()
        message = _Message()
        try:
            while self.r.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == 0xFF:
                    try:
                        if event := self._read(message.l):
                            put(event)
                    except (OSError, ValueError):     # one click that is not understood does not end the lesson
                        pass
                self.r.DispatchMessageW(ctypes.byref(message))
        finally:
            self._devices(1, None)                    # 1: nothing more comes
            self.r.DestroyWindow(window)

    def _read(self, handle: int) -> dict | None:
        room, size = ctypes.create_string_buffer(256), UINT(256)
        got = self.r.GetRawInputData(handle, 0x10000003, room, ctypes.byref(size), ctypes.sizeof(_Head))
        if got in (0, 0xFFFFFFFF):
            return None
        kind, now = _Head.from_buffer(room).type, time.monotonic()
        if kind == 0:
            m = _RawMouse.from_buffer(room, ctypes.sizeof(_Head))
            if m.buttons & 0x400:
                return {"do": "wheel", "at": now, "down": m.data < 0, "where": self.front()}
            for table, do in ((DOWN, "down"), (UP, "up")):
                for bit, name in table.items():
                    if m.buttons & bit:
                        if self.r.GetSystemMetrics(23):      # a left-handed mouse
                            name = {"left": "right", "right": "left"}[name]
                        x, y = self.desk.cursor()
                        return {"do": do, "at": now, "button": name, "x": x, "y": y, "where": self.where(self.desk.under(x, y))}
            return None
        if kind != 1:
            return None
        k = _RawKey.from_buffer(room, ctypes.sizeof(_Head))
        if k.vk in (0, 255):
            return None
        if k.message not in (0x100, 0x104):
            self.down.discard(k.vk)
            return None
        again = k.vk in self.down
        self.down.add(k.vk)
        if k.vk in (16, 17, 18, 20, 91, 92, 144, 160, 161, 162, 163, 164, 165):
            return None
        ctrl, alt, shift, win = 17 in self.down, 18 in self.down, 16 in self.down, bool({91, 92} & self.down)
        char = self._char(k.vk, k.scan, shift, ctrl and alt) if ctrl == alt and not win else ""      # Ctrl and Alt together: the sign of the third row
        return {"do": "key", "at": now, "vk": k.vk, "char": char, "again": again, "ctrl": ctrl and not char, "alt": alt and not char, "shift": shift, "win": win, "where": self.front()}

    def _char(self, vk: int, scan: int, shift: bool, third: bool) -> str:
        state, room = (ctypes.c_ubyte * 256)(), ctypes.create_unicode_buffer(8)
        state[16] = 0x80 if shift else 0
        state[17] = state[18] = 0x80 if third else 0
        state[20] = self.r.GetKeyState(20) & 1        # caps lock
        layout = self.r.GetKeyboardLayout(self.r.GetWindowThreadProcessId(self.desk.active(), None))
        n = self.r.ToUnicodeEx(vk, scan, ctypes.byref(state), room, 8, 4, layout)      # 4: leaves the accents he is typing alone
        text = room.value[:n] if n > 0 else ""
        return text if text >= " " and text != "\x7f" else ""
