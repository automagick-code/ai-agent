"""The controls of a window as Windows names them for screen readers (UI Automation), asked directly through COM, without any other program.
The PowerShell way knows old windows only as nameless panes; this one knows them all. Only used by core/desktop.py."""
from __future__ import annotations

import ctypes
import time

KINDS = {50000: "Button", 50001: "Calendar", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Hyperlink", 50006: "Image", 50007: "ListItem", 50008: "List", 50009: "Menu", 50010: "MenuBar", 50011: "MenuItem",
         50012: "ProgressBar", 50013: "RadioButton", 50014: "ScrollBar", 50015: "Slider", 50016: "Spinner", 50017: "StatusBar", 50018: "Tab", 50019: "TabItem", 50020: "Text", 50021: "ToolBar", 50022: "ToolTip", 50023: "Tree",
         50024: "TreeItem", 50025: "Custom", 50026: "Group", 50027: "Thumb", 50028: "DataGrid", 50029: "DataItem", 50030: "Document", 50031: "SplitButton", 50032: "Window", 50033: "Pane", 50034: "Header", 50035: "HeaderItem",
         50036: "Table", 50037: "TitleBar", 50038: "Separator"}
RECT, KIND, NAME, FOCUS, ENABLED, PASSWORD, AWAY, VALUE, CHOSEN, TOGGLE = 30001, 30003, 30005, 30008, 30010, 30019, 30022, 30045, 30079, 30086
CAN_VALUE, CAN_CHOOSE, CAN_TOGGLE = 30043, 30036, 30041      # is there such a thing at all; else Windows answers with a usual value


class _Guid(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _Variant(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint16), ("r", ctypes.c_uint16 * 3), ("value", ctypes.c_uint64), ("more", ctypes.c_uint64)]


def _call(this, place: int, *args, types=()):
    """A function of a COM object by its place in the table."""
    table = ctypes.cast(this, ctypes.POINTER(ctypes.c_void_p))[0]
    f = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(ctypes.cast(table, ctypes.POINTER(ctypes.c_void_p))[place])
    return f(this, *args)


def _free(this) -> None:
    if this:
        table = ctypes.cast(this, ctypes.POINTER(ctypes.c_void_p))[0]
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(ctypes.cast(table, ctypes.POINTER(ctypes.c_void_p))[2])(this)


def _ask(element, what: int, oleaut):
    v = _Variant()
    if _call(element, 10, what, ctypes.byref(v), types=(ctypes.c_int, ctypes.c_void_p)) < 0:
        return None
    try:
        if v.kind == 8:
            return ctypes.wstring_at(v.value) if v.value else ""
        if v.kind == 11:
            return bool(v.value & 0xFFFF)
        if v.kind == 3:
            return ctypes.c_int32(v.value & 0xFFFFFFFF).value
        if v.kind == 0x2005 and v.value:              # four numbers with a point: x, y, width, height
            return list((ctypes.c_double * 4).from_address(ctypes.c_uint64.from_address(v.value + 16).value))
        return None
    finally:
        oleaut.VariantClear(ctypes.byref(v))


# what a control can do by itself, asked in this order: (number, its name for COM, place of the function)
PRESS = ((10000, "{fb377fbe-8ea6-46d5-9c73-6499642d3059}", 3), (10015, "{94cf8058-9b8d-4ab9-8bfd-4cd0a33c8c70}", 3), (10010, "{a8efa66a-0fda-421a-9194-38021f3578ea}", 3))      # invoke, toggle, choose
FILL = (10002, "{a94cd8b1-0844-4cd6-9d2d-640537ab39e9}", 3)


def _do(element, control: dict, text, ole, oleaut) -> bool:
    """True = done, and for a text also read back."""
    guid = lambda t: (g := _Guid(), ole.CLSIDFromString(ctypes.c_wchar_p(t), ctypes.byref(g)))[0]      # noqa: E731
    for number, iid, place in (PRESS if text is None else (FILL,)):
        part = ctypes.c_void_p()
        if _call(element, 14, number, ctypes.byref(guid(iid)), ctypes.byref(part), types=(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)) < 0 or not part.value:
            continue
        try:
            if text is None:
                if _call(part.value, place) >= 0:
                    return True
                continue
            oleaut.SysAllocString.restype = ctypes.c_void_p
            word = oleaut.SysAllocString(ctypes.c_wchar_p(text.replace("\r\n", "\n").replace("\n", "\r\n")))      # as Enter does it in a field of Windows
            try:
                if _call(part.value, place, word, types=(ctypes.c_void_p,)) < 0:
                    return False
            finally:
                oleaut.SysFreeString(ctypes.c_void_p(word))
            return str(_ask(element, VALUE, oleaut) or "").replace("\r\n", "\n").strip() == text.strip()
        finally:
            _free(part.value)
    return False


def act(window: int, control: dict, text: str | None = None) -> bool:
    """Finds the control of the last look again (same kind, name and place) and presses it or fills it in."""
    return _walk(window, 1500, 12, (control, text))


def controls(window: int, most: int = 500, seconds: float = 12) -> list[dict]:
    return _walk(window, most, seconds)


def _walk(window: int, most: int, seconds: float, want=None):
    ole, oleaut = ctypes.WinDLL("ole32"), ctypes.WinDLL("oleaut32")
    ole.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
    ole.CoCreateInstance.restype = ctypes.c_long
    begun, end = ole.CoInitializeEx(None, 0) >= 0, time.monotonic() + seconds
    guid = lambda text: (g := _Guid(), ole.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g)))[0]      # noqa: E731
    p, holds, out = ctypes.c_void_p, [], []

    def got(this, place, *args, types=()):
        """The object a function hands over; kept, so that all are let go at the end."""
        x = p()
        code = _call(this, place, *args, ctypes.byref(x), types=(*types, p))
        if code < 0 or not x.value:
            raise ValueError(f"UI Automation says {code & 0xFFFFFFFF:08x} at {place}")
        holds.append(x.value)
        return x.value
    try:
        root = p()
        code = ole.CoCreateInstance(ctypes.byref(guid("{ff48dba4-60ef-4201-aa87-54103eef594e}")), None, 1, ctypes.byref(guid("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")), ctypes.byref(root))
        if code < 0:
            raise ValueError(f"UI Automation is not there: {code & 0xFFFFFFFF:08x}")
        holds.append(root.value)
        element = got(root.value, 6, window, types=(p,))
        found = got(element, 6, 4, got(root.value, 18), types=(ctypes.c_int, p))      # all below it that Windows calls controls
        count = ctypes.c_int()
        _call(found, 3, ctypes.byref(count), types=(p,))
        for n in range(min(count.value, most * 3)):
            if len(out) >= most or time.monotonic() > end:
                break
            one = p()
            if _call(found, 4, n, ctypes.byref(one), types=(ctypes.c_int, p)) < 0 or not one.value:
                continue
            try:
                ask = lambda what, e=one.value: _ask(e, what, oleaut)      # noqa: E731
                box = ask(RECT)
                if not box or box[2] < 2 or ask(AWAY):
                    continue
                secret = bool(ask(PASSWORD))
                if want:
                    c, text = want
                    here = [int(box[0]), int(box[1]), int(box[0] + box[2]), int(box[1] + box[3])]
                    if KINDS.get(ask(KIND), "Custom") == c["type"] and " ".join(str(ask(NAME) or "").split()) == c["name"] and max(abs(p_ - q) for p_, q in zip(here, c["rect"])) <= 3:
                        return not secret and ask(ENABLED) is not False and _do(one.value, c, text, ole, oleaut)
                    continue
                value = "" if secret or not ask(CAN_VALUE) else str(ask(VALUE) or "")[:300]
                if ask(CAN_TOGGLE):
                    value = {0: "off", 1: "on"}.get(ask(TOGGLE), "half")
                if ask(CAN_CHOOSE) and ask(CHOSEN):
                    value = "chosen"
                out.append({"type": KINDS.get(ask(KIND), "Custom"), "name": ask(NAME) or "", "value": value, "on": ask(ENABLED) is not False, "secret": secret, "focus": bool(ask(FOCUS)),
                            "rect": [int(box[0]), int(box[1]), int(box[0] + box[2]), int(box[1] + box[3])]})
            finally:
                _free(one.value)
        return False if want else out
    finally:
        for x in reversed(holds):
            _free(x)
        if begun:
            ole.CoUninitialize()
