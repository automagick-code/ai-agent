"""Which control is under the mouse, which one takes the keys: asked through UI Automation (as in core/uia.py), for a lesson. Only used by core/teach_eyes.py.
A control: {"type", "name", "value", "secret", "near", "in", "opens", "rect"}. secret: True = a password box, False = surely none, None = Windows did not say."""
from __future__ import annotations

import ctypes

from . import desktop, uia

P = ctypes.c_void_p
ACTS = {"Button", "CheckBox", "ComboBox", "Edit", "Hyperlink", "ListItem", "MenuItem", "RadioButton", "Slider", "Spinner", "TabItem", "TreeItem", "DataItem", "SplitButton", "HeaderItem", "Document"}
HELP, OPENS = 30013, 30028


class Look:
    def __init__(self) -> None:
        self.desk, self.root, self.walker, self._programs = desktop.Desktop(), None, None, {}

    # ---------- windows ----------
    def where(self, id_: int) -> dict:
        """{"id", "title", "program", "kind"} of a window."""
        if id_ and id_ not in self._programs:
            if len(self._programs) > 500:
                self._programs.clear()
            self._programs[id_] = (self.desk.program(id_), self.desk.kind(id_))
        program, kind = self._programs.get(id_, ("", ""))
        return {"id": id_, "title": self.desk.title(id_) if id_ else "", "program": program, "kind": kind}

    def front(self) -> dict:
        return self.where(self.desk.active())

    def windows(self) -> list[dict]:
        return [self.where(w["id"]) for w in self.desk.windows()]

    def cursor(self) -> tuple[int, int]:
        return self.desk.cursor()

    def under(self, x: int, y: int) -> dict:
        return self.where(self.desk.under(x, y))

    def place(self, where: dict, x: int, y: int) -> str:
        """The last way out: in words where in the window it is."""
        try:
            a, b, c, d = self.desk.rect(where["id"])
        except (OSError, KeyError):
            return ""
        if c <= a or d <= b:
            return ""
        tall = ("top", "middle", "bottom")[min(2, max(0, 3 * (y - b) // (d - b)))]
        wide = ("left", "middle", "right")[min(2, max(0, 3 * (x - a) // (c - a)))]
        return "in the middle" if tall == wide else f"at the {tall}" if wide == "middle" else f"on the {wide}" if tall == "middle" else f"at the {tall} {wide}"

    # ---------- controls ----------
    def open(self) -> None:
        """Once at the start, on the thread that asks."""
        self.desk.real()
        self.ole, self.oleaut = ctypes.WinDLL("ole32"), ctypes.WinDLL("oleaut32")
        self.ole.CoCreateInstance.argtypes, self.ole.CoCreateInstance.restype = [P, P, ctypes.c_uint32, P, P], ctypes.c_long
        self.ole.CLSIDFromString.argtypes = [ctypes.c_wchar_p, P]
        self.oleaut.VariantClear.argtypes = [P]
        self.begun, root = self.ole.CoInitializeEx(None, 0) >= 0, P()
        guid = lambda text: (g := uia._Guid(), self.ole.CLSIDFromString(text, ctypes.byref(g)))[0]      # noqa: E731
        code = self.ole.CoCreateInstance(ctypes.byref(guid("{ff48dba4-60ef-4201-aa87-54103eef594e}")), None, 1, ctypes.byref(guid("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")), ctypes.byref(root))
        if code < 0 or not root.value:
            raise ValueError(f"Windows does not name its buttons: {code & 0xFFFFFFFF:08x}")
        self.root = root.value
        self.walker = self._got(self.root, 14)

    def close(self) -> None:
        for x in (self.walker, self.root):
            uia._free(x)
        self.walker = self.root = None
        if getattr(self, "begun", False):
            self.ole.CoUninitialize()

    def _got(self, this, place: int, *args, types=()) -> int | None:
        x = P()
        return x.value if uia._call(this, place, *args, ctypes.byref(x), types=(*types, P)) >= 0 and x.value else None

    def _ask(self, element, what: int):
        return uia._ask(element, what, self.oleaut)

    def _name(self, element) -> str:
        return " ".join(str(self._ask(element, uia.NAME) or self._ask(element, HELP) or "").split())[:120]

    def _kind(self, element) -> str:
        return uia.KINDS.get(self._ask(element, uia.KIND), "Custom")

    def _tell(self, e) -> dict:
        box, secret = self._ask(e, uia.RECT), self._ask(e, uia.PASSWORD)
        out = {"type": self._kind(e), "name": self._name(e), "value": "", "secret": secret, "near": "", "in": "", "opens": bool(self._ask(e, OPENS)),
               "rect": [int(box[0]), int(box[1]), int(box[0] + box[2]), int(box[1] + box[3])] if box else []}
        if self._ask(e, uia.CAN_TOGGLE):
            out["value"] = {0: "off", 1: "on"}.get(self._ask(e, uia.TOGGLE), "")
        elif secret is False and self._ask(e, uia.CAN_VALUE):
            out["value"] = str(self._ask(e, uia.VALUE) or "")[:5000]
        return out

    def _label(self, e) -> str:
        """A text that stands beside it: the ones before it first, then the ones behind."""
        for step in (7, 6):                           # GetPreviousSibling, GetNextSibling
            at, many = e, []
            try:
                for _ in range(3):
                    at = self._got(self.walker, step, at, types=(P,))
                    if not at:
                        break
                    many.append(at)
                    if self._kind(at) == "Text" and (name := self._name(at)):
                        return name
            finally:
                for x in many:
                    uia._free(x)
        return ""

    def _whole(self, first) -> dict:
        """The control that acts: the word on a button belongs to the button. Its label when it has no name, and the list or bar it is in."""
        chain = [first]
        try:
            for _ in range(5):
                up = self._got(self.walker, 3, chain[-1], types=(P,))
                if not up:
                    break
                chain.append(up)
            kinds = [self._kind(e) for e in chain]
            at = next((n for n, k in enumerate(kinds[:4]) if k in ACTS), 0)
            out = self._tell(chain[at])
            asked = [self._ask(e, uia.PASSWORD) for e in chain[:at]]      # a password box inside something bigger stays one
            if True in asked or None in asked:
                out.update(secret=True if True in asked else out["secret"] or None, value="")
            if not out["name"]:
                out["name"] = next((name for e in chain[:at] if (name := self._name(e))), "")
            if not out["name"]:
                out["near"] = self._label(chain[at])
            out["in"] = next((name for e, k in zip(chain[at + 1:], kinds[at + 1:]) if k in ("List", "Tree", "ToolBar", "Table", "DataGrid", "Group", "Tab", "Menu") and (name := self._name(e))), "")
            return out
        finally:
            for x in chain:
                uia._free(x)

    def at(self, x: int, y: int) -> dict | None:
        e = self._got(self.root, 7, desktop._Point(x, y), types=(desktop._Point,)) if self.root else None
        return self._whole(e) if e else None

    def focused(self) -> dict | None:
        """The control that takes the keys."""
        e = self._got(self.root, 8) if self.root else None
        return self._whole(e) if e else None
