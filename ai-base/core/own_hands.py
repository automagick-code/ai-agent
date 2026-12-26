"""Mouse and keyboard in the window of the agent's own browser. The same rules as in browse.py: only websites on the list, no typing into password boxes, and what needs his yes goes through the tool "browser".

What stands on the page is asked from the page itself, not from Windows, so a password never comes along; everything around the page (address bar, tabs, menus) is left alone."""
from __future__ import annotations

from . import browse, browse_gate, by_hand, click_rules, job_pages, own_browser, pass_store
from .policy import NotRun

TYPES = {"textbox": "Edit", "password box": "Edit", "list": "ComboBox", "button": "Button", "link": "Hyperlink", "checkbox": "CheckBox", "radio": "RadioButton", "tab": "TabItem", "slider": "Slider", "option": "ListItem", "switch": "CheckBox", "file box": "Button"}
MOVES = {"tab", "enter", "return", "space", "esc", "escape", "up", "down", "left", "right", "home", "end", "pageup", "pagedown", "backspace", "delete", "del", "shift"}
WITH_CTRL = {"a", "c", "v", "x", "z", "home", "end", "left", "right", "backspace", "delete"}
ASK = "{} Use the tool browser (op read, then op click): there the user gets the question. It was not done."


class Guard:
    """Made anew for every action on this window."""

    def __init__(self, access, desk, id_: int) -> None:
        if access.opt("browser.on") is not True:
            raise NotRun(browse.OFF)
        if by_hand.now(access.base):
            raise NotRun(browse.HIS)
        self.access, self.d, self.id = access, desk, id_
        self.tab = browse._tab(access)                # "use op open" when there is no page of this chat
        self.host = browse._here(access, self.tab)
        self.own = job_pages.mine(self.tab.url())     # a page this job made itself: nothing to ask there
        self.tab.show()

    def _area(self) -> tuple[float, float, float]:
        """Where the page itself is on the screen: left, top, and how many points of the screen one of the page is."""
        big = self.tab.js("() => [innerWidth, innerHeight]")
        rows = [c["rect"] for c in self.d.controls(self.id) if c.get("type") == "Document" and c.get("rect")]
        rect = max(rows, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)
        if not rect or rect[2] - rect[0] < 50 or not big[0]:
            raise ValueError("Windows does not say where the page is in this window. Use the tool browser instead.")
        return rect[0], rect[1], (rect[2] - rect[0]) / big[0]

    def controls(self) -> list[dict]:
        left, top, size = self._area()
        self.tab.read()                               # numbers them
        out = []
        for c in self.tab.js("() => __own.places()"):
            x, y, w, h = c["rect"]
            hidden = c["kind"] == "password box"
            out.append({"type": TYPES.get(c["kind"], "Button"), "name": self._clean(c["name"]), "value": "" if hidden else self._clean(c["value"]), "on": c["on"], "secret": hidden, "focus": c["focus"],
                        "rect": [round(left + x * size), round(top + y * size), round(left + (x + w) * size), round(top + (y + h) * size)]})
        return out

    def _clean(self, text: str) -> str:
        return pass_store.hide(self.access.base, text, self.host)

    def _human(self) -> None:
        if not self.own and browse_gate._human(self.tab):
            raise NotRun(browse.STOPPED)

    def _button(self, d: dict) -> None:
        if self.own:
            return
        if (no := click_rules.forbidden(d)):
            raise NotRun(no)
        if d["kind"] == "file box":
            raise NotRun("Files are not sent with this browser. The user does that by hand.")
        if (why := click_rules.reasons(d)):
            raise NotRun(ASK.format(f"This one needs his yes: {'; '.join(why)}."))

    def press(self, x: int, y: int) -> None:
        """Just before the mouse button goes down there."""
        left, top, one = self._area()
        a, b, size = (x - left) / one, (y - top) / one, self.tab.js("() => [innerWidth, innerHeight]")
        if not (0 <= a < size[0] and 0 <= b < size[1]):
            raise NotRun("That is outside of the page itself. Tabs, menus and the address bar of this browser are not used: another address goes with the tool browser, op open.")
        self._human()
        d = self.tab.js("(x, y) => __own.at(x, y)", a, b)
        if d == "frame" and not self.own:
            raise NotRun("There is a frame of another website. It is not used.")
        if isinstance(d, dict):
            self._button(d)

    def _enter(self, d: dict | None) -> None:
        """What would the Enter key do? It presses the form's button, or in a chat box it sends."""
        if not d or self.own:
            return
        if d["kind"] not in ("textbox", "password box", "list"):
            return self._button(d)
        after = self.tab.js("() => __own.enter()")
        if after == "sends":
            raise NotRun(ASK.format("Enter may send what stands in this box. For a new line in a text use op fill."))
        if after:
            self._button(after)

    def _focus(self) -> dict | None:
        d = self.tab.js("() => __own.focused()")
        if d == "outside":
            raise NotRun("The page itself does not have the keyboard now. Click into a field of the page first; the address bar and menus of this browser are not used.")
        if d == "frame":
            raise NotRun("There is a frame of another website. It is not used.")
        return d

    def _writes(self, d: dict | None) -> None:
        if d and d["kind"] == "password box":
            raise NotRun("That is a password box. Only the app types a kept password: tool browser, op password.")
        if d and d.get("own_card"):
            raise NotRun("That box is for a bank card. Only the user fills it in.")

    def write(self, text: str) -> None:
        """Before letters are typed."""
        self._human()
        d = self._focus()
        self._writes(d)
        if not self.own and (not d or d["kind"] not in ("textbox", "list")):
            raise NotRun("No field of the page has the keyboard. Click into one first.")
        if "\n" in text:
            self._enter(d)

    def key(self, names: list[str]) -> None:
        """Before one combination of keys."""
        self._human()
        rest, ctrl = [n for n in names if n not in ("shift", "ctrl", "control")], {"ctrl", "control"} & set(names)
        letter = not ctrl and len(rest) == 1 and len(rest[0]) == 1
        if not letter and any(n not in (WITH_CTRL if ctrl else MOVES) for n in rest):
            raise NotRun(f"{'+'.join(names)} is not used in this browser. Allowed are letters, enter, tab, space, the arrows, page up and down, home, end, delete, and ctrl with a, c, v, x, z.")
        d = self._focus()
        if letter or ctrl or set(rest) & {"space", "backspace", "delete", "del"}:
            self._writes(d)
        if set(rest) & {"enter", "return"} or "space" in rest and d and d["kind"] != "textbox":
            self._enter(d)

    def picture(self) -> None:
        """Before a picture of the window is looked at."""
        text = self.tab.js("() => __own.bare()")
        if text is None or self._clean(text) != text:
            raise NotRun("A password can be seen on this page now, so no picture of it is taken. Use op look or the tool browser, op read.")

    @staticmethod
    def refuse(what: str) -> None:
        raise NotRun(f"{what} is not used in the agent's browser.")


def is_own(access, desk, id_: int) -> bool:
    """Known by the number of its process, not by its title."""
    mine, owner = own_browser.peek(access.base) if access else None, getattr(desk, "owner", None)
    return bool(mine and mine.running() and owner and owner(id_) == mine.process.pid)


def of(access, desk, id_: int):
    """A guard when this window is the agent's own browser, else None."""
    return Guard(access, desk, id_) if is_own(access, desk, id_) else None
