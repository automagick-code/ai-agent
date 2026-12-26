"""One tab of the agent's own browser, for one chat: open, read, press, fill, and the typing of a kept password. The rules (who may what) stand in browse.py.

The tab itself can only go to websites on the list: every new address, also one it is sent on to, is held for a moment and looked at first."""
from __future__ import annotations

import time
import urllib.parse

from . import devtools, job_pages, live, pass_store, site_rules
from .own_page_js import LIB

WORLD = "agent"
BAD = {"gone": "That number is not on the page any more. Read the page again (op read).", "changed": "The page changed since you looked at it. Read it again (op read), then press the right number.", "grey": "It is grey: it can not be used now.",
       "hidden": "It is not to be seen on the page now. Read the page again.", "secret": "That is a password box. You never type there: op password with the name of a kept password, or op new_password for a new account.",
       "card": "That box is for a bank card. Only the user fills it in, by hand, in the window of the agent's browser. Ask him.", "choice": "That is not one of its choices. They stand in the page text.", "kind": "Nothing can be typed there. Use op click.",
       "frame": "The box is in a frame.", "https": "This page is not a safe (https) page.", "host": "This password belongs to another website.", "box": "That is not a password box.", "action": "This form would send the password unprotected.",
       "long": "The box takes fewer characters than this password has.", "lost": "The page did not take the text."}


class Tab:
    """allowed() -> the websites on this job's list, asked anew each time."""

    def __init__(self, browser, allowed) -> None:
        self.browser, self.allowed = browser, allowed
        self.cdp = browser.start()
        self.target, self.session = browser.tab()
        self.held, self.said, self.yes_until, self.passed, self.human_ok = "", [], 0.0, None, ""
        self.failed, self.declined, self.wants = "", "", {}      # wants: buttons whose page asked "are you sure?"
        self.cdp.on("Fetch.requestPaused", self._look)
        self.cdp.on("Page.javascriptDialogOpening", self._dialog)
        for method, params in (("Page.enable", {}), ("Page.setInterceptFileChooserDialog", {"enabled": True}), ("Page.addScriptToEvaluateOnNewDocument", {"source": LIB, "worldName": WORLD}),
                               ("Fetch.enable", {"patterns": [{"resourceType": "Document", "requestStage": "Request"}]})):
            self.cdp.call(method, params, self.session)

    def ok(self, url: str) -> bool:
        if job_pages.mine(url):
            return True
        try:
            return site_rules.fits(site_rules.host(url), self.allowed())
        except ValueError:
            return False

    def _look(self, p: dict, session: str) -> None:
        if session != self.session:
            return
        url = p.get("request", {}).get("url", "")
        if p.get("frameId") == self.target and p.get("resourceType") == "Document" and not self.ok(url):
            self.held = url
            self.cdp.send("Fetch.failRequest", {"requestId": p["requestId"], "errorReason": "Aborted"}, session)
        else:
            self.cdp.send("Fetch.continueRequest", {"requestId": p["requestId"]}, session)

    def _dialog(self, p: dict, session: str) -> None:
        """A small window of the page: a question gets a yes only right after he said yes to the button."""
        if session != self.session:
            return
        yes = p.get("type") in ("alert", "beforeunload") or p.get("type") == "confirm" and time.monotonic() < self.yes_until
        self.said.append(f"The page showed a small window: {str(p.get('message') or '')[:300]!r}. " + ("" if p.get("type") in ("alert", "beforeunload") else "It was answered with yes, as the user had said." if yes else "It was answered with no. To say yes, press the same button again: then the user is asked."))
        if p.get("type") == "confirm" and not yes:
            self.declined = str(p.get("message") or "a question of the page")[:300]
        self.cdp.send("Page.handleJavaScriptDialog", {"accept": yes}, session)

    def js(self, body: str, *args, timeout: float = 20):
        """body: a function in LIB's world. Errors never carry what was given to it."""
        try:
            world = self.cdp.call("Page.createIsolatedWorld", {"frameId": self.target, "worldName": WORLD}, self.session)["executionContextId"]
            ask = {"executionContextId": world, "returnByValue": True, "userGesture": True, "awaitPromise": False}
            self.cdp.call("Runtime.callFunctionOn", {**ask, "functionDeclaration": f"() => {{ return {LIB}; }}"}, self.session)
            got = self.cdp.call("Runtime.callFunctionOn", {**ask, "functionDeclaration": body, "arguments": [{"value": a} for a in args]}, self.session, timeout=timeout)
        except devtools.Gone:
            raise
        except (KeyError, ValueError):
            raise ValueError("The page changed or did not answer just now. Read it again (op read).") from None
        if "exceptionDetails" in got:
            raise ValueError("The page stopped the app's look at it. Read it again (op read).")
        return got.get("result", {}).get("value")

    def url(self) -> str:
        """The real address, from the browser, not from the page."""
        frame = self.cdp.call("Page.getFrameTree", {}, self.session)["frameTree"]["frame"]
        self.failed = frame.get("unreachableUrl") or ""
        return frame.get("url") or ""

    def document(self) -> str:
        return self.cdp.call("Page.getFrameTree", {}, self.session)["frameTree"]["frame"].get("loaderId", "")

    def settle(self, most: float = 12) -> None:
        """Until the page stands still."""
        end, before = time.monotonic() + most, None
        time.sleep(.3)
        while time.monotonic() < end and not live.stopped():
            try:
                now = self.js("() => [document.readyState, document.body ? document.body.textContent.length : 0, location.href]")
            except devtools.Gone:
                raise
            except ValueError:
                now = None
            if now and now[0] == "complete" and now == before:
                return
            before = now
            time.sleep(.4)

    # ---------- what it can do ----------
    def go(self, url: str) -> None:
        self.held, self.said = "", []
        got = self.cdp.call("Page.navigate", {"url": url}, self.session, timeout=60)
        if self.held:
            return
        if got.get("errorText") and got["errorText"] != "net::ERR_ABORTED":
            why = self.browser.guard.blocked.get(urllib.parse.urlsplit(url).hostname or "") if self.browser.guard else ""
            raise ValueError(f"The page could not be opened: {why or got['errorText']}")
        self.settle()

    def back(self) -> None:
        rows = self.cdp.call("Page.getNavigationHistory", {}, self.session)
        older = [e for e in rows["entries"][:rows["currentIndex"]] if e["url"].startswith("http")]
        if not older:
            raise ValueError("There is no page before this one.")
        self.held, self.said = "", []
        self.cdp.call("Page.navigateToHistoryEntry", {"entryId": older[-1]["id"]}, self.session)
        self.settle()

    def read(self) -> dict:
        return self.js("() => __own.read()")

    def describe(self, number: int) -> dict:
        d = self.js("(n) => __own.describe(n)", number)
        if not d:
            raise ValueError(BAD["gone"])
        return d

    def click(self, number: int, key: str, asked: bool) -> None:
        self.held, self.said, self.yes_until = "", [], time.monotonic() + 8 if asked else 0.0
        self.declined = ""
        how = self.js("(n, k, s) => __own.click(n, k, s)", number, key, asked, timeout=30)
        if how != "ok":
            raise ValueError(BAD[how])
        self.settle()
        if self.declined:                             # the next press of the same button asks him that question
            self.wants[key] = self.declined

    def fill(self, number: int, text: str) -> str:
        how = self.js("(n, t) => __own.fill(n, t)", number, text)
        if how[0] != "ok":
            raise ValueError(BAD[how[0]])
        return how[1]

    def type_secret(self, number: int, host: str, secret: str) -> None:
        """The only way a password gets into a page. The page's own address is compared in the same breath as the typing (own_page_js)."""
        how = self.js("(n, h, t) => __own.type(n, h, t)", number, host, secret)
        if how != "ok":
            raise ValueError(BAD.get(how, BAD["lost"]))

    def show(self) -> None:
        """The window to the front, because he has something to do in it."""
        try:
            info = self.cdp.call("Browser.getWindowForTarget", {"targetId": self.target})
            if info.get("bounds", {}).get("windowState") == "minimized":
                self.cdp.call("Browser.setWindowBounds", {"windowId": info["windowId"], "bounds": {"windowState": "normal"}})
            self.cdp.call("Page.bringToFront", {}, self.session)
        except ValueError:
            pass

    def close(self) -> None:
        self.cdp.off(self._look)
        self.cdp.off(self._dialog)
        self.browser.close(self.target)
        if not self.browser.pages:
            self.browser.stop()


def kept_here(base, host: str) -> str:
    rows = pass_store.names_for(base, host)
    return "Kept passwords for this website (op password, name): " + "; ".join(rows) if rows else "There is no kept password for this website. For a new account: op new_password. Else the user adds one under Tools > Browser, or takes them in there from his browser's export file; never ask for a password in the chat."
