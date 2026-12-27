"""The page shown in the Model hub: a tab of the hidden browser as a stream of pictures, with mouse, wheel and keyboard going back in.

The browser says when something was drawn (its screencast, used only as a signal: its pictures are soft); then a sharp picture is taken at the size of the
user's screen. A page that rests costs nothing. Nobody looking = no pictures and the page is frozen. What is typed is passed on and kept nowhere, not even in an error message."""
from __future__ import annotations

import threading
import time
import urllib.parse

from . import devtools, webguard

PAUSE = 0.03           # seconds between two pictures while the page moves
AWAY = 9               # seconds without a question from the panel = nobody is looking
MOUSE = {"down": "mousePressed", "up": "mouseReleased", "move": "mouseMoved", "wheel": "mouseWheel"}

# The page's own "copy" buttons: what they copy is handed to the panel, which puts it on the user's clipboard. Only right after a click.
COPY = """(() => { const tell = window.__hubCopy; delete window.__hubCopy; if (!tell || window.top !== window) return;
  const say = (t) => { if (navigator.userActivation && navigator.userActivation.isActive) tell(String(t).slice(0, 200000)); };
  const c = navigator.clipboard; if (c) c.writeText = (t) => { say(t); return Promise.resolve(); };
  const run = document.execCommand.bind(document);
  document.execCommand = (n, ...a) => { if (String(n).toLowerCase() === "copy") { const e = document.activeElement;
    say(e && e.selectionStart != null ? e.value.slice(e.selectionStart, e.selectionEnd) : getSelection()); return true; } return run(n, ...a); };
})()"""
SELECTED = """(() => { const e = document.activeElement; if (e && e.type === "password") return "";
  if (e && /^(INPUT|TEXTAREA)$/.test(e.tagName) && e.selectionStart != null) return e.value.slice(e.selectionStart, e.selectionEnd);
  return String(getSelection()); })()"""
CURSOR = """((x, y) => { const e = document.elementFromPoint(x, y); if (!e) return "default"; const c = getComputedStyle(e).cursor;
  if (c !== "auto") return c; if (/^(TEXTAREA)$/.test(e.tagName) || (e.tagName === "INPUT" && !/button|submit|checkbox|radio|file/.test(e.type))) return "text";
  return [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim()) ? "text" : "default"; })(%f, %f)"""
# Pages this one points to that explain how to run the model: they become tabs.
GUIDES = """(() => { const seen = new Set([location.href.split("#")[0]]), out = [];
  for (const a of document.querySelectorAll("a[href]")) { const u = a.href.split("#")[0], t = (a.innerText || "").trim().replace(/\\s+/g, " ");
    if (!/^https?:/.test(u) || seen.has(u) || !/(^|\\.)unsloth\\.ai$/.test(a.hostname) || !(/docs/.test(u))) continue;
    if (a.closest("nav,aside,header,footer")) continue; if (a.pathname.length < 7) continue;
    seen.add(u); out.push({ url: u, text: t.slice(0, 60) }); if (out.length > 3) break; } return out; })()"""


# Hugging Face keeps a third of the width for a column that ends soon (his word, 12-26 22:11). It goes above the text, side by side, and the text gets the whole width.
WIDE = """(() => { if (location.hostname !== "huggingface.co") return; const css = `@media (min-width: 768px) {
 main div[class*="md:grid-cols-12"]:has(> section[class*="md:col-span-5"]) { display: flex !important; flex-direction: column !important; }
 main div[class*="md:grid-cols-12"] > section[class*="md:col-span-5"] { order: -1; flex: none; border: 0 !important; border-bottom: 1px solid #8884 !important; padding: 16px 0 !important; columns: 3 280px; column-gap: 32px; }
 main div[class*="md:grid-cols-12"] > section[class*="md:col-span-5"] > * { break-inside: avoid; }
 main div[class*="md:grid-cols-12"] > section[class*="md:col-span-5"] > div[class^="divider"] { display: none; }
 main div[class*="md:grid-cols-12"] > section[class*="md:col-span-7"] { padding-top: 12px !important; } }`;
 const put = () => { if (!document.head) return void setTimeout(put, 10); const s = document.createElement("style"); s.textContent = css; document.head.append(s); }; put(); })()"""


class View:
    def __init__(self, browser) -> None:
        self.browser = browser
        self.changed = threading.Condition()
        self.opening = threading.RLock()
        self.target = self.session = ""
        self.size = (900, 600, 1.0)
        self.frame = {"n": 0, "data": ""}
        self.state = self._blank()
        self.n = 0                                   # counts changes of the state
        self.viewer = ""
        self.seen = 0.0                              # when the panel last asked
        self.casting = False
        self._known: set[int] = set()                # signals since the last new picture; taking one makes the browser draw a few times itself
        self._look_again = 0.0                       # until then a script may still add links to the page
        self._still = threading.Lock()               # while a picture is taken the browser scales the page for a moment: a click would land elsewhere
        self._visit = 0                              # counts changes of page
        self._leaving = 0.0                          # until then the old page is on its way out: no sharp picture of it
        self._shot = threading.Event()

    @staticmethod
    def _blank() -> dict:
        return {"url": "", "title": "", "loading": False, "back": False, "forward": False, "message": "", "guides": [], "copied": ""}

    # --- what the panel sees ---

    def _say(self, **what) -> None:
        with self.changed:
            if any(self.state.get(k) != v for k, v in what.items()):
                self.state.update(what)
                self.n += 1
                self.changed.notify_all()

    def poll(self, viewer: str, frame: int, state: int, wait: float = 4) -> dict:
        """The newest picture and state, as soon as either is newer than what the panel has. The last panel to open is the one that is served."""
        self.seen = self.browser.touched = time.monotonic()
        with self.changed:
            self.changed.wait_for(lambda: self.frame["n"] > frame or self.n > state or viewer != self.viewer or not self._here(), wait)
            self.seen = self.browser.touched = time.monotonic()
            if viewer != self.viewer:
                return {"gone": "The page is shown in another window of the app."}
            if not self._here():
                return {"gone": "The hidden browser was closed."}
            out: dict = {"state_n": self.n, "frame_n": self.frame["n"]}
            if self.n > state:
                out["state"] = dict(self.state)
                self.state["copied"] = ""
            if self.frame["n"] > frame:
                out["frame"] = dict(self.frame)
        if not self.casting:
            self._cast(True)
        return out

    def _here(self) -> bool:
        return bool(self.session) and self.browser.running()

    # --- opening ---

    def open(self, url: str, viewer: str, width: int, height: int, scale: float) -> dict:
        url = webguard.clean_url(url)
        with self.opening:
            self.seen = self.browser.touched = time.monotonic()
            with self.changed:
                self.viewer = viewer
                self.changed.notify_all()
            if not self._here():
                self._attach()
            self.resize(width, height, scale)
            self.go(url)
            self._cast(True)
        return {"frame_n": self.frame["n"], "state_n": self.n}

    def _attach(self) -> None:
        self.target, self.session = self.browser.open()
        cdp, mine = self.browser.cdp, self.session
        self.state = self._blank()
        self.casting = False
        for method, handler in (("Page.screencastFrame", self._quick), ("Page.frameNavigated", self._navigated), ("Page.navigatedWithinDocument", self._within),
                                ("Page.frameStartedLoading", self._started), ("Page.frameStoppedLoading", self._stopped), ("Page.windowOpen", self._window),
                                ("Runtime.bindingCalled", self._copied)):
            cdp.on(method, lambda p, s, handler=handler: s == mine and handler(p))
        cdp.on("Browser.downloadWillBegin", lambda p, s: self._say(loading=False, message=f"Downloads are blocked in this view ({p.get('suggestedFilename', 'a file')}). "
                                                                   "Use the Download button above for model files, or open the page in your browser."))
        cdp.on("Target.targetDestroyed", lambda p, s: p.get("targetId") == self.target and self._lost(mine))
        cdp.on("Target.targetCrashed", lambda p, s: p.get("targetId") == self.target and self._lost(mine))
        cdp.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, mine)
        cdp.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "dark"}]}, mine)      # like the app itself
        cdp.call("Runtime.addBinding", {"name": "__hubCopy"}, mine)
        cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": COPY}, mine)
        cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": WIDE}, mine)
        threading.Thread(target=self._paint, args=(mine,), daemon=True).start()

    def _lost(self, session: str) -> None:
        """The page crashed or closed itself: the next open() makes a new tab."""
        if self.session == session:
            self.session, self.casting = "", False
            self.browser.close(self.target)
            with self.changed:
                self.changed.notify_all()

    def go(self, url: str) -> None:
        url = webguard.clean_url(url)
        self._say(loading=True, message="", url=url, guides=[])
        self._leaving = time.monotonic() + 8
        self.browser.cdp.send("Page.navigate", {"url": url}, self.session)

    def act(self, what: str) -> None:
        cdp = self.browser.cdp
        if what == "reload":
            cdp.send("Page.reload", {}, self.session)
        elif what == "stop":
            cdp.send("Page.stopLoading", {}, self.session)
        elif what in ("back", "forward"):
            history = cdp.call("Page.getNavigationHistory", {}, self.session)
            i = history["currentIndex"] + (1 if what == "forward" else -1)
            if 0 <= i < len(history["entries"]) and history["entries"][i]["url"].startswith("http"):
                cdp.send("Page.navigateToHistoryEntry", {"entryId": history["entries"][i]["id"]}, self.session)
        else:
            raise ValueError("unknown action")

    def resize(self, width: int, height: int, scale: float) -> None:
        """width, height in the page's own pixels; scale = screen pixels per page pixel."""
        size = (max(300, min(3000, int(width))), max(200, min(3000, int(height))), max(0.5, min(4.0, float(scale))))
        if size == self.size and self.frame["n"]:
            return
        self.size = size
        self._fit()
        if self.casting:
            self._cast(True)

    def _fit(self) -> None:
        """Sets the size. Also after every change of page: a picture cut off by it leaves the page scaled, and clicks beside their target."""
        width, height, scale = self.size
        self.browser.cdp.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": scale, "mobile": False}, self.session)

    # --- what the browser tells ---

    def _main(self, frame: str) -> bool:
        return frame == self.target                  # the main frame carries the id of its tab

    def _navigated(self, p: dict) -> None:
        frame = p["frame"]
        if frame.get("parentId"):
            return
        self._leaving = 0.0
        self._visit += 1
        with self._still:
            self._fit()
        url = frame.get("unreachableUrl") or frame.get("url", "")
        message = ""
        if frame.get("unreachableUrl"):
            message = self.browser.guard.blocked.get(urllib.parse.urlsplit(url).hostname or "", "") or "This page could not be reached."
        if url.startswith("http"):
            self._say(url=url, message=message, guides=[])
        self._history()
        self.casting = False
        self._cast(True)

    def _within(self, p: dict) -> None:
        if self._main(p.get("frameId", "")) and p.get("url", "").startswith("http"):
            self._say(url=p["url"])
            self._history()

    def _started(self, p: dict) -> None:
        if self._main(p.get("frameId", "")):
            self._say(loading=True)

    def _stopped(self, p: dict) -> None:
        if self._main(p.get("frameId", "")):
            self._history()
            self._say(loading=False, guides=self.value(GUIDES) or [])
            self._look_again = time.monotonic() + 12
            self._nudge()

    def _history(self) -> None:
        got = self.browser.cdp.call("Page.getNavigationHistory", {}, self.session)
        i, entries = got["currentIndex"], got["entries"]
        self._say(title=entries[i].get("title", "") if entries else "", back=i > 0 and entries[i - 1]["url"].startswith("http"), forward=i + 1 < len(entries))

    def _window(self, p: dict) -> None:
        """A link that wants a new window opens right here; one that nobody clicked is dropped. The window itself is closed by hubbrowser."""
        if p.get("userGesture") and p.get("url", "").startswith(("http://", "https://")):
            self.go(p["url"])
        else:
            self._say(message="A pop-up window was blocked.")

    def _copied(self, p: dict) -> None:
        if p.get("name") == "__hubCopy" and p.get("payload"):
            self._say(copied=p["payload"])

    # --- pictures ---

    def _cast(self, on: bool) -> None:
        """Starts or stops the stream. A page in the middle of a change refuses to start; the next event or question tries again."""
        cdp = self.browser.cdp
        if not self._here():
            return
        try:
            if on:
                cdp.call("Page.setWebLifecycleState", {"state": "active"}, self.session)
                cdp.send("Page.stopScreencast", {}, self.session)          # a running one refuses a second start, and keeps the size it began with
                cdp.call("Page.startScreencast", {"format": "jpeg", "quality": 40, "maxWidth": 12000, "maxHeight": 12000}, self.session)
                self.casting = True
                self._nudge()
            elif self.casting:
                self.casting = False
                cdp.call("Page.stopScreencast", {}, self.session)
                cdp.call("Page.setWebLifecycleState", {"state": "frozen"}, self.session)
        except ValueError:
            pass

    def _nudge(self) -> None:
        self._shot.set()

    def _quick(self, p: dict) -> None:
        self.browser.cdp.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]}, self.session)
        what = hash(p["data"])
        if what not in self._known:
            self._known.add(what)
            self._nudge()

    def _paint(self, session: str) -> None:
        """Takes the pictures, and checks whether anybody is still looking."""
        while self.session == session and self.browser.running():
            if not self._shot.wait(1):
                if self.casting and time.monotonic() - self.seen > AWAY:
                    self._cast(False)
                continue
            if not self.casting or time.monotonic() < self._leaving:
                time.sleep(0.05)
                continue
            self._shot.clear()
            try:
                with self._still:
                    visit = self._visit
                    data = self.browser.cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 86, "optimizeForSpeed": True}, session, 3,
                                                 lambda: self._visit != visit)["data"]
            except ValueError:                       # asked in the middle of a change of page: that question is never answered
                self._shot.set()
                time.sleep(0.1)
                continue
            if data != self.frame["data"]:
                self._known.clear()
                with self.changed:
                    self.frame = {"n": self.frame["n"] + 1, "data": data}
                    self.changed.notify_all()
            if not self.state["guides"] and time.monotonic() < self._look_again and (found := self.value(GUIDES)):
                self._say(guides=found)
            time.sleep(PAUSE)
        with self.changed:
            self.changed.notify_all()

    # --- what the user does ---

    def input(self, viewer: str, events: list) -> dict:
        """[{t: down|up|move|wheel, x, y, b, n, m, dx, dy} | {t: key, down, key, code, vk, text, m} | {t: text, text}]. Answers with the mouse cursor to show."""
        if viewer != self.viewer or not self._here():
            raise ValueError("The page is no longer open here.")
        last, todo = None, []
        for e in events[:400]:
            kind = e.get("t")
            if kind in MOUSE:
                x, y = float(e.get("x", 0)), float(e.get("y", 0))
                button = e.get("b") if e.get("b") in ("left", "middle") else "none"
                todo.append(("Input.dispatchMouseEvent", {"type": MOUSE[kind], "x": x, "y": y, "button": button, "buttons": 1 if e.get("held") else 0,
                                                          "clickCount": int(e.get("n", 0)), "modifiers": int(e.get("m", 0)),
                                                          "deltaX": float(e.get("dx", 0)), "deltaY": float(e.get("dy", 0))}))
                last = (x, y) if kind == "move" else last
            elif kind == "key":
                text = str(e.get("text", ""))[:8] if e.get("down") else ""
                todo.append(("Input.dispatchKeyEvent", {"type": "keyUp" if not e.get("down") else "keyDown" if text else "rawKeyDown", "key": str(e.get("key", "")),
                                                        "code": str(e.get("code", "")), "windowsVirtualKeyCode": int(e.get("vk", 0)), "modifiers": int(e.get("m", 0)),
                                                        **({"text": text} if text else {}), **({"commands": ["selectAll"]} if e.get("all") and e.get("down") else {})}))
            elif kind == "text":
                todo.append(("Input.insertText", {"text": str(e.get("text", ""))[:100_000]}))
        cdp = self.browser.cdp
        with self._still:
            for method, params in todo[:-1]:
                cdp.send(method, params, self.session)
            if todo:
                try:
                    cdp.call(*todo[-1], self.session, 2)     # answered = the page has had it, and all before it
                except devtools.Gone:
                    raise
                except ValueError:
                    pass                                     # a slow page; it will come to it
        return {"cursor": self.value(CURSOR % last)} if last else {}

    def value(self, expression: str, seconds: float = 3):
        try:
            got = self.browser.cdp.call("Runtime.evaluate", {"expression": expression, "returnByValue": True}, self.session, seconds)
        except ValueError:
            return None
        return got.get("result", {}).get("value")

    def selection(self) -> str:
        return str(self.value(SELECTED) or "")

    def hide(self, viewer: str) -> None:
        if viewer == self.viewer:
            self.seen = 0.0
            self._cast(False)


def of(app) -> View:
    from . import hubbrowser
    got = getattr(app, "hub_view", None)
    if got is None:
        got = app.hub_view = View(hubbrowser.of(app))
    return got
