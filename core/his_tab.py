"""One tab in his own browser, for one chat, worked through the extension (bridge.py): open, read, press, fill. The rules (who may what) stand in browse.py and browse_gate.py.

A tab the app opened can only show websites on the list: every other address is stopped before it loads. A tab of his own (op here) is not fenced, there the address is looked at before every step."""
from __future__ import annotations

import base64
import time

from . import bridge, link_front, live

BAD = {"gone": "That number is not on the page any more. Read the page again (op read).", "changed": "The page changed since you looked at it. Read it again (op read), then press the right number.", "grey": "It is grey: it can not be used now.",
       "hidden": "It is not to be seen on the page now. Read the page again.", "secret": "That is a password box. You never type there. The user's browser fills in its own kept login by itself; is the box empty: op password (number) puts in the one the app keeps for this website, op new_password makes one for a new account. Else ask the user to sign in there himself.",
       "card": "That box is for a bank card. Only the user fills it in, by hand, in that tab. Ask him.", "choice": "That is not one of its choices. They stand in the page text.", "kind": "Nothing can be typed there. Use op click."}


class Tab:
    """hosts(): the websites it may show, asked anew each time."""

    def __init__(self, hosts, id_: int | None = None) -> None:
        self.hosts, self.id, self.his = hosts, id_, id_ is not None
        self.files: list[dict] = []
        self.held, self.said, self.passed, self.wall, self.wants = "", [], None, "", {}
        self._url = self._doc = self.declined = self.what = ""      # what: what the box filled last asks for (name, e-mail ...)
        self.small = False                            # his yes to this step lets it work on a website that is not well known (site_check.py)
        self.hear, self.behind, self.deaf = False, None, ""      # hear: listen to the data of every page (browser.with); behind: (page, what was heard), see behind.py
        self.pointer = False                          # browser.pointer
        self.told: set = set()                         # what was said about a website in this tab already
        self.within = False                           # the payment looked at last is inside his limit (site_own.py)
        self.private = False                          # in a private window: no logins, and its cookies are gone when it closes
        self.place = "tab"                            # where the app opens it: tab (behind), window (of its own), front
        self.mouse = (300.0, 200.0)                   # where the mouse was on this page last (core/manner.py)
        self.failed = self.fresh = False              # fresh: the app has just typed a new password there

    def _take(self, got: dict) -> dict:
        self.id, self._url, self._doc = got.get("tab", self.id), str(got.get("url") or ""), str(got.get("doc") or "")
        self.held, self.failed, self.declined = str(got.get("held") or ""), bool(got.get("failed")), str(got.get("declined") or "")
        self.files = [f for f in got.get("files") or [] if isinstance(f, dict)]      # downloads that wait for a yes (extension/downloads.js)
        for kind, text, yes in got.get("said") or []:
            self.said.append(f"The page showed a small window: {str(text)[:300]!r}. " + ("" if kind in ("alert", "beforeunload") else "It was answered with yes, as the user had said." if yes else "It was answered with no. To say yes, press the same button again: then the user is asked."))
        return got

    def heard(self, got: dict) -> None:
        """What was heard while it loaded or after a press. On the same page it comes to what is there already."""
        if not isinstance(h := got.get("heard"), dict):
            return
        from . import behind
        self.deaf = str(h.get("deaf") or "")
        rows = behind.rows(h)
        if self.behind and self.behind[0] == self.document():
            had = {r["text"] for r in self.behind[1]}
            rows = [*self.behind[1], *(r for r in rows if r["text"] not in had)][-80:]
        self.behind = (self.document(), rows)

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
        if self.place == "front" and (self.id is None or self.his):      # its first page of this job; after that it does not take the front away again
            link_front.soon(bridge.status()["browser"])
        try:
            self.heard(self._take(bridge.call("open", 60, tab=None if self.his else self.id, url=url, hosts=self.hosts(), place=self.place, **({"priv": True} if self.private else {}), **({"hear": True} if self.hear else {}))))
        except ValueError as exc:
            if "noprivate" not in str(exc):
                raise
            raise ValueError("The user's browser does not let the app open a private window yet. Tell him: on the browser's page with extensions, at Symphony, Details, switch on \"Allow in Private\" (or Incognito). Nothing was opened.") from None
        self.his = False

    def take(self, url: str) -> None:
        self._take(bridge.call("take", tab=self.id, url=url))

    def allow(self) -> None:
        bridge.call("allow", tab=self.id, hosts=self.hosts())

    def leave(self) -> None:
        """Off a page it must not be on. His own tab stays as it is."""
        if not self.his:
            try:
                bridge.call("leave", 10, tab=self.id)
            except ValueError:                        # closed, or an older extension
                pass

    def back(self) -> None:
        self.said = []
        self._take(bridge.call("back", 40, tab=self.id))

    def picture(self) -> bytes:
        """The visible part of the page, as a JPEG."""
        got = str(bridge.call("shot", 30, tab=self.id) or "")
        if len(got) < 100:
            raise ValueError("The browser gave no picture of the page. Use op read.")
        return base64.b64decode(got)

    def sight(self) -> dict:
        """{data: the picture with numbers, base64, marks: [[number, kind, name]]}"""
        got = bridge.call("sight", 40, tab=self.id)
        if not isinstance(got, dict) or len(str(got.get("data") or "")) < 100:
            raise ValueError("The browser gave no picture of the page. Use op read.")
        return got

    def frames(self, pick: list | None = None) -> list:
        """The frames in the page: [id, address] of all, or [address, words] of those picked. An older extension knows no such order."""
        try:
            return bridge.call("frames", 20, tab=self.id, **({"pick": pick} if pick is not None else {})) or []
        except bridge.Gone:
            raise
        except ValueError:
            return []

    def overhear(self) -> dict:
        """The page is loaded anew while the app listens to the data it fetches (behind.py)."""
        if self.his:
            raise ValueError("That is a tab of the user's own: it is not loaded anew behind his back. Open the address with op open, then op behind.")
        got = bridge.call("behind", 60, tab=self.id)
        self._take(got)
        return got

    def parts(self, op: str, arg):
        """What is known of the page's parts, or repeats on it (site_parts.py). An older extension knows no such order."""
        try:
            return bridge.call("parts", 20, tab=self.id, op=op, arg=arg)
        except bridge.Gone:
            raise
        except ValueError:
            return None

    def teach(self) -> None:
        bridge.call("lesson", 20, tab=self.id)

    def scroll(self, amount: int) -> list:
        return bridge.call("scroll", 20, tab=self.id, amount=amount)

    def little(self, number: int) -> str:
        """A small picture of one button, base64, "" = none: for the log, when the button has no name."""
        try:
            got = str(bridge.call("shot", 12, tab=self.id, number=number) or "")
        except (bridge.Gone, ValueError, OSError):
            return ""
        return got if 100 < len(got) < 40000 else ""

    def read(self) -> dict:
        return self.run("read") or {}

    def describe(self, number: int) -> dict:
        d = self.run("describe", number)
        if not d:
            raise ValueError(BAD["gone"])
        return d

    def _show(self, number: int) -> None:
        """The pointer on the page, for his eyes (page.js, own.point). Never a reason to stop."""
        if self.pointer:
            try:
                if self.run("point", number):
                    time.sleep(.45)                   # it is on its way
            except (ValueError, OSError):
                pass

    def click(self, number: int, key: str, asked: bool, manner=None) -> None:
        """manner: how it is done on this website (core/manner.py); None or the fastest = pressed at once."""
        self.said, hand = [], None
        self._show(number)
        if manner and manner.way != "any":
            at = self.run("aim", number, key)
            if at.get("how") == "ok" and at.get("w"):
                hand = manner.press(self.mouse, at)
                self.mouse = tuple(hand["way"][-1][:2])
        got = bridge.call("click", 40, tab=self.id, number=number, key=key, asked=asked, **({"hand": hand} if hand else {}), **({"hear": True} if self.hear else {}))
        if got["how"] != "ok":
            raise ValueError(BAD.get(got["how"], BAD["gone"]))
        self.heard(self._take(got))
        if self.declined:                             # the next press of the same button asks him that question
            self.wants[key] = self.declined

    def fill(self, number: int, text: str, rests: list | None = None) -> str:
        """rests: milliseconds after each letter, then it is typed; empty = filled at once."""
        self._show(number)
        how = self._type(number, text, rests) if text and rests else None
        how = how or self.run("fill", number, text) or ["gone"]
        if how[0] != "ok":
            raise ValueError(BAD.get(how[0], BAD["gone"]))
        self.what = str(how[2] if len(how) > 2 else "")
        return how[1]

    def _type(self, number: int, text: str, rests: list) -> list | None:
        """None = this box can not be typed into like that: it is filled."""
        text, at = text.replace("\r\n", "\n"), 0
        while at < len(text):
            to, spent = at, 0
            while to < len(text) and to - at < 60 and spent < 4000:
                spent, to = spent + rests[min(to, len(rests) - 1)], to + 1
            stop = live.stopped()
            how = bridge.call("type", 40, tab=self.id, number=number, text="" if stop else text[at:to], rests=rests[at:to], first=at == 0, last=stop or to >= len(text))
            if how == "plain":
                return None
            if how == "lost":
                raise ValueError(f"The page took the cursor out of the box while it was typed. About {at} of {len(text)} letters are in it. Read the page again (op read).")
            if how != "ok":
                return [how]
            if stop:
                raise ValueError("The user stopped it. The text is only partly in the box.")
            live.say(f"Typing into the page: {to} of {len(text)} letters")
            at = to
        return self.run("typed", number)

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
