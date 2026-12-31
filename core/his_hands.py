"""Mouse and keyboard in his browser (his word, 12-26 15:44: it has to work with "straight up mouse and keyboard control"). Only in the tab of this chat, only on websites he said yes to, and with the same rules as the tool browser (browse_gate.py).

What stands on the page is asked from the page itself through the extension, not from Windows, so a password never comes along. Everything around the page (address bar, tabs, menus, his other tabs) is left alone. Without the extension his browser is not touched at all."""
from __future__ import annotations

from . import bridge, browse, browse_gate, click_rules, his_browser, job_pages, site_check, site_own, site_rules
from .policy import NotRun

TYPES = {"textbox": "Edit", "password box": "Edit", "list": "ComboBox", "button": "Button", "link": "Hyperlink", "checkbox": "CheckBox", "radio": "RadioButton", "tab": "TabItem", "slider": "Slider", "option": "ListItem", "switch": "CheckBox", "file box": "Button"}
MOVES = {"tab", "enter", "return", "space", "esc", "escape", "up", "down", "left", "right", "home", "end", "pageup", "pagedown", "backspace", "delete", "del", "shift"}
WITH_CTRL = {"a", "c", "v", "x", "z", "home", "end", "left", "right", "backspace", "delete"}
ASK = "{} Use the tool browser (op read, then op click): there the user gets the question. It was not done."
OTHER = "The user has another page in front of him in this browser. Only the tab of your job is used with the mouse: tool browser, op open brings it up (or op here, when he speaks of the page he is on)."


class Guard:
    """Made anew for every action on this window."""

    def __init__(self, access, desk, id_: int) -> None:
        if access.opt("browser.on") is not True:
            raise NotRun(browse.OFF)
        self.access, self.d, self.id = access, desk, id_
        self.tab = browse.tab_of(access)                # "use op open" when there is no page of this chat
        self.host = browse.here(access, self.tab)
        self.own = job_pages.mine(self.tab.url())     # a page this job made itself: nothing to ask there
        self.tab.show()
        front = bridge.call("front") or {}
        if front.get("tab") != self.tab.id or front.get("title") and not str(next((w["title"] for w in desk.windows() if w["id"] == id_), "")).startswith(str(front["title"])[:40]):
            raise NotRun(OTHER)

    def _area(self) -> tuple[float, float, float]:
        """Where the page itself is on the screen: left, top, and how many points of the screen one of the page is."""
        big = self.tab.run("inner")
        rows = [c["rect"] for c in self.d.controls(self.id) if c.get("type") == "Document" and c.get("rect")]
        rect = max(rows, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)
        if not rect or rect[2] - rect[0] < 50 or not big[0]:
            raise ValueError("Windows does not say where the page is in this window. Use the tool browser instead.")
        return rect[0], rect[1], (rect[2] - rect[0]) / big[0]

    def controls(self) -> list[dict]:
        left, top, size = self._area()
        self.tab.read()                               # numbers them
        out = []
        for c in self.tab.run("places"):
            x, y, w, h = c["rect"]
            hidden = c["kind"] == "password box"
            out.append({"type": TYPES.get(c["kind"], "Button"), "name": c["name"], "value": "" if hidden else c["value"], "on": c["on"], "secret": hidden, "focus": c["focus"],
                        "rect": [round(left + x * size), round(top + y * size), round(left + (x + w) * size), round(top + (y + h) * size)]})
        return out

    def _button(self, d: dict) -> None:
        if self.own:
            return
        if (no := click_rules.forbidden(d)):
            raise NotRun(no)
        if d["kind"] == "file box":
            raise NotRun("Files are not sent this way. The user does that by hand.")
        if d.get("login") and d["kind"] in ("button", "link") and not site_rules.may_sign_in(self.access.base, self.access.chat_id, self.host):
            raise NotRun(ASK.format("Signing in needs his yes."))
        site_check.press(self.access, d)
        if site_check.step(self.access, self.host, "click", d):
            raise NotRun(ASK.format("On this kind of website it only reads, so pressing there needs his yes."))
        if (why := click_rules.left(click_rules.reasons(d), site_own.opt(self.access.base, self.host, self.access.opt))):
            raise NotRun(ASK.format(f"This one needs his yes: {'; '.join(why)}."))

    def press(self, x: int, y: int) -> None:
        """Just before the mouse button goes down there."""
        left, top, one = self._area()
        a, b, size = (x - left) / one, (y - top) / one, self.tab.run("inner")
        if not (0 <= a < size[0] and 0 <= b < size[1]):
            raise NotRun("That is outside of the page itself. Tabs, menus and the address bar of this browser are not used: another address goes with the tool browser, op open.")
        d = self.tab.run("at", a, b)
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
        after = self.tab.run("enter")
        if after == "sends":
            raise NotRun(ASK.format("Enter may send what stands in this box. For a new line in a text use op fill."))
        if after:
            self._button(after)

    def _focus(self) -> dict | None:
        d = self.tab.run("focused")
        if d == "outside":
            raise NotRun("The page itself does not have the keyboard now. Click into a field of the page first; the address bar and menus of this browser are not used.")
        if d == "frame":
            raise NotRun("There is a frame of another website. It is not used.")
        return d

    def _writes(self, d: dict | None) -> None:
        if d and d["kind"] == "password box":
            raise NotRun("That is a password box. The browser fills in its own kept login, nobody types there.")
        if d and d.get("own_card"):
            raise NotRun("That box is for a bank card. Only the user fills it in.")
        if not self.own and site_check.step(self.access, self.host, "fill", d):
            raise NotRun(ASK.format("On this kind of website it only reads, so writing there needs his yes.").replace("op click", "op fill"))

    def write(self, text: str) -> None:
        """Before letters are typed."""
        d = self._focus()
        self._writes(d)
        if not self.own and (not d or d["kind"] not in ("textbox", "list")):
            raise NotRun("No field of the page has the keyboard. Click into one first.")
        if "\n" in text:
            self._enter(d)

    def key(self, names: list[str]) -> None:
        """Before one combination of keys."""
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
        if not self.tab.run("bare"):
            raise NotRun("A password can be seen on this page now, so no picture of it is taken. Use op look or the tool browser, op read.")

    @staticmethod
    def refuse(what: str) -> None:
        raise NotRun(f"{what} is not used in the browser.")


def has_tab(access) -> bool:
    """Has this chat a tab in his browser? Then the browser's windows stand in the list of windows."""
    return bool(access and access.opt("browser.on") is True and bridge.there() and browse._key(access) in browse._tabs)


def window(access, desk) -> dict | None:
    """He named no window: the one with the tab of this job, brought to its front (12-30: "scroll" on a page of the job asked him for mouse and keyboard, because it did not say where)."""
    if not has_tab(access):
        return None
    tab = browse.tab_of(access)
    tab.show()
    front = bridge.call("front") or {}
    title = str(front.get("title") or "")[:40]
    if front.get("tab") != tab.id or not title:
        return None
    return next((w for w in desk.windows() if str(w["title"]).startswith(title) and his_browser.is_browser(desk.program(w["id"]))), None)


def of(access, desk, id_: int):
    """A guard when this window is his browser and the extension is in it, else None."""
    program = getattr(desk, "program", None)
    if not program or not his_browser.is_browser(program(id_)) or not access or access.opt("browser.on") is not True or not bridge.there():
        return None
    return Guard(access, desk, id_)
