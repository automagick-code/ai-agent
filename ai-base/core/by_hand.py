"""He works in the agent's own browser himself: signs up, signs in, does the check for humans. While he does, the model can do nothing there.

The profile keeps him signed in, so often no password is needed at all. When he sends off a password in this tab, the app asks him (a bar on its page) whether to keep the login.
Until he answers it is only in memory, ten minutes at most; it never goes to the model, a log or a page. Only in this tab, only the page itself, only over https."""
from __future__ import annotations

import json
import secrets
import threading
import time

from . import browser_yes, own_browser, own_page, pass_store, site_rules

LAST = 600                                            # seconds an unanswered question keeps the password in memory
_tabs: dict[str, "HandTab"] = {}
_offers: dict[str, dict] = {}                         # id -> {base, host, user, secret, time}
_lock = threading.RLock()
WATCH = r"""(() => {
if (globalThis.__hand || window.top !== window) return; globalThis.__hand = true;
const shown = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; }, typed = new WeakSet(); let last = "";
document.addEventListener("input", (e) => { if (e.isTrusted) typed.add(e.composedPath()[0]); }, true);
const all = (root = document) => [...root.querySelectorAll("*")].flatMap((el) => [...(el.localName === "input" ? [el] : []), ...(el.shadowRoot ? all(el.shadowRoot) : [])]);
const look = () => {
  if (location.protocol !== "https:" || location.port !== "" || !globalThis.__keep) return;
  const inputs = all(), boxes = inputs.filter((el) => el.type === "password" && el.value && typed.has(el)); 
  const names = inputs.filter((el) => ["text", "email", "tel"].includes(el.type) && el.value && shown(el));
  const first = boxes[0], before = first ? names.filter((el) => el.compareDocumentPosition(first) & 4) : names;
  const user = (names.find((el) => /username|email/i.test(el.autocomplete)) || names.find((el) => el.type === "email") || before.at(-1) || {}).value || "";
  let word = ""; if (boxes.length) { const v = boxes.map((el) => el.value); word = v.find((x, i) => v.indexOf(x) !== i) || (boxes.find((el) => el.autocomplete === "new-password") || boxes[0]).value; }
  const now = JSON.stringify({ host: location.hostname, user, word }); if (now !== last && (word || user)) { last = now; globalThis.__keep(now); }
};
document.addEventListener("submit", look, true);
document.addEventListener("keydown", (e) => { if (e.isTrusted && e.key === "Enter") look(); }, true);
document.addEventListener("click", (e) => { if (e.isTrusted && e.composedPath().some((el) => el.matches?.("button,[type=submit],[role=button]") && !/show|hide|reveal|eye/i.test((el.getAttribute("aria-label") || "") + el.className + el.textContent))) look(); }, true);
})()"""


class HandTab(own_page.Tab):
    """He may go anywhere in it, except to this PC and the home network."""

    def __init__(self, browser) -> None:
        super().__init__(browser, lambda: [])
        self.users: dict[str, str] = {}               # website -> the user name of a step before the password
        self.cdp.on("Runtime.bindingCalled", self._sent)
        for method, params in (("Page.setInterceptFileChooserDialog", {"enabled": False}), ("Runtime.enable", {}), ("Runtime.addBinding", {"name": "__keep", "executionContextName": own_page.WORLD}),
                               ("Page.addScriptToEvaluateOnNewDocument", {"source": WATCH, "worldName": own_page.WORLD})):
            self.cdp.call(method, params, self.session)

    def ok(self, url: str) -> bool:
        try:
            return bool(site_rules.host(url))
        except ValueError:
            return False

    def _dialog(self, p: dict, session: str) -> None:
        """He answers the small windows of a page himself."""

    def _sent(self, p: dict, session: str) -> None:
        if session != self.session or p.get("name") != "__keep":
            return
        try:
            got = json.loads(p.get("payload") or "")
            host, user, word = site_rules.clean(got["host"]), str(got["user"])[:200], got["word"]
            if user:
                self.users[host] = user
            if word:
                pass_store.check(word)
                offer(self.browser.base, host, user or self.users.get(host, ""), word)
        except (ValueError, KeyError, TypeError):
            pass

    def close(self) -> None:
        self.cdp.off(self._sent)
        super().close()


def offer(base, host: str, user: str, word: str) -> None:
    pass_store.hush(word)
    if pass_store.same(base, host, user, word):       # he signed in with one that is kept already
        return
    with _lock:
        for id_ in [i for i, o in _offers.items() if o["base"] == str(base) and o["host"] == host]:
            del _offers[id_]                          # the newest try counts
        id_ = secrets.token_hex(6)
        _offers[id_] = {"base": str(base), "host": host, "user": user, "word": word, "time": time.monotonic()}
        clock = threading.Timer(LAST, _offers.pop, (id_, None))
        clock.daemon = True
        clock.start()


def now(base) -> HandTab | None:
    """The tab he works in, None when he does not."""
    with _lock:
        tab = _tabs.get(str(base))
        if tab and not (tab.cdp.alive and tab.browser.running() and tab.target in tab.browser.pages):      # he closed it
            _tabs.pop(str(base), None)
            tab.browser.by_hand, tab = False, None
        return tab


def start(base, url: str = "") -> None:
    with _lock:
        browser, tab = own_browser.of(base), now(base)
        if not tab:
            tab = _tabs[str(base)] = HandTab(browser)
            browser.by_hand = True                    # his second windows stay open ("sign in with ...")
    if url:
        tab.go(url)
    tab.show()


def done(base) -> None:
    """He is ready: his tabs close, the logins stay in the browser."""
    with _lock:
        tab = now(base)
        _tabs.pop(str(base), None)
    if not tab:
        return
    tab.browser.by_hand = False
    for t in tab.cdp.call("Target.getTargets").get("targetInfos", []):
        if t.get("type") == "page" and t["targetId"] not in tab.browser.pages:
            tab.cdp.send("Target.closeTarget", {"targetId": t["targetId"]})
    tab.close()


def view(base) -> dict:
    """For the bar on the page: never the password."""
    with _lock:
        for id_ in [i for i, o in _offers.items() if time.monotonic() - o["time"] > LAST]:
            _offers.pop(id_, None)
        rows = [{"id": i, "host": o["host"], "user": o["user"]} for i, o in _offers.items() if o["base"] == str(base)]
    return {"hand": bool(now(base)), "offers": rows}


def answer(base, id_: str, keep: bool, user: str | None = None) -> str:
    with _lock:
        one = _offers.get(id_)
        if not one or one["base"] != str(base):
            raise ValueError("That question is over. Add the login by hand on this page.")
        if keep:
            row = pass_store.keep(base, one["host"], one["user"] if user is None else str(user), one["word"])
            browser_yes.given(base, row["id"])
        _offers.pop(id_, None)                        # only now: when the lock did not work he can press again
    return f"Kept as {row['name']}, for {row['host']} only. The agent may use it." if keep else "Not kept."
