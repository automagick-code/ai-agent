"""One tab in his own browser, for one chat, worked through the extension (bridge.py): open, read, press, fill. The rules (who may what) stand in browse.py and browse_gate.py.

A tab the app opened can only show websites on the list: every other address is stopped before it loads. A tab of his own (op here) is not fenced, there the address is looked at before every step."""
from __future__ import annotations

from . import bridge

BAD = {"gone": "That number is not on the page any more. Read the page again (op read).", "changed": "The page changed since you looked at it. Read it again (op read), then press the right number.", "grey": "It is grey: it can not be used now.",
       "hidden": "It is not to be seen on the page now. Read the page again.", "secret": "That is a password box. You never type there. The user's browser fills in its own kept login by itself; is the box empty: op password (number) puts in the one the app keeps for this website, op new_password makes one for a new account. Else ask the user to sign in there himself.",
       "card": "That box is for a bank card. Only the user fills it in, by hand, in that tab. Ask him.", "choice": "That is not one of its choices. They stand in the page text.", "kind": "Nothing can be typed there. Use op click."}


class Tab:
    """hosts(): the websites it may show, asked anew each time."""

    def __init__(self, hosts, id_: int | None = None) -> None:
        self.hosts, self.id, self.his = hosts, id_, id_ is not None
        self.held, self.said, self.passed, self.wall, self.wants = "", [], None, "", {}
        self._url = self._doc = self.declined = self.what = ""      # what: what the box filled last asks for (name, e-mail ...)
        self.within = False                           # the payment looked at last is inside his limit (site_own.py)
        self.failed = self.fresh = False              # fresh: the app has just typed a new password there

    def _take(self, got: dict) -> dict:
        self.id, self._url, self._doc = got.get("tab", self.id), str(got.get("url") or ""), str(got.get("doc") or "")
        self.held, self.failed, self.declined = str(got.get("held") or ""), bool(got.get("failed")), str(got.get("declined") or "")
        for kind, text, yes in got.get("said") or []:
            self.said.append(f"The page showed a small window: {str(text)[:300]!r}. " + ("" if kind in ("alert", "beforeunload") else "It was answered with yes, as the user had said." if yes else "It was answered with no. To say yes, press the same button again: then the user is asked."))
        return got

    def state(self) -> None:
        """The real address, from the browser, not from the page."""
        self._take(bridge.call("state", tab=self.id))

    def url(self) -> str:
        return self._url

    def document(self) -> str:
        return self._doc

    def run(self, op: str, *args):
        return bridge.call("run", tab=self.id, op=op, args=list(args))

    def go(self, url: str) -> None:
        self.said = []
        self._take(bridge.call("open", 60, tab=None if self.his else self.id, url=url, hosts=self.hosts()))
        self.his = False

    def take(self, url: str) -> None:
        self._take(bridge.call("take", tab=self.id, url=url))

    def allow(self) -> None:
        bridge.call("allow", tab=self.id, hosts=self.hosts())

    def back(self) -> None:
        self.said = []
        self._take(bridge.call("back", 40, tab=self.id))

    def read(self) -> dict:
        return self.run("read") or {}

    def describe(self, number: int) -> dict:
        d = self.run("describe", number)
        if not d:
            raise ValueError(BAD["gone"])
        return d

    def click(self, number: int, key: str, asked: bool) -> None:
        self.said = []
        got = bridge.call("click", 40, tab=self.id, number=number, key=key, asked=asked)
        if got["how"] != "ok":
            raise ValueError(BAD.get(got["how"], BAD["gone"]))
        self._take(got)
        if self.declined:                             # the next press of the same button asks him that question
            self.wants[key] = self.declined

    def fill(self, number: int, text: str) -> str:
        how = self.run("fill", number, text) or ["gone"]
        if how[0] != "ok":
            raise ValueError(BAD.get(how[0], BAD["gone"]))
        self.what = str(how[2] if len(how) > 2 else "")
        return how[1]

    def secret(self, number: int, text: str, host: str, both: bool) -> int:
        """A kept password into its box (both: into every password box of the form). Gives how many it went into."""
        return int(bridge.call("secret", 30, tab=self.id, number=number, text=text, host=host, both=both) or 0)

    def show(self) -> None:
        """This tab to the front of its window, because he has something to do in it. His other programs stay where they are."""
        try:
            bridge.call("show", 10, tab=self.id)
        except ValueError:
            pass

    def close(self) -> None:
        bridge.call("close", 10, tab=self.id)
