"""ANOTHER MODEL FOR THE EYES (his words 12-31 19:28: "a setting that tells it to switch when it uses the vision mode"). The first time a reply looks at the picture of a page (tool browser, op look) the model he chose for that is loaded, works on to the end of the reply, and then the one from before comes back. Never to and fro for each look: every change costs a minute or two.
Settings: browser.model (off, ask, auto), browser.model_timed (timed jobs too). Which one: switcher.choose(base, "sight", key), on the page Browser; else the best in the tests by sight (core/short, kind sight). Only a model that can see is ever taken.
It stands around switcher.Inside (another model for programming in the middle of a job): while this one holds the card, that one waits."""
from __future__ import annotations

import time

from . import approvals, switcher, timers, usage

NAME = "websites, by sight"


def eyes(app) -> list[dict]:
    """The models on this PC that can see: [{key, label}]."""
    return [{"key": q["key"], "label": f"{m['name']} \u00b7 {q['quant']}"} for m in app.get_scan()["models"] for q in m["quants"] if q.get("mmproj")]


def wanted(app) -> str:
    """The model that is to look, "" = the one that is loaded."""
    key = switcher.best(app, "sight")
    return key if key and (app.find_quant(key)[1].get("mmproj")) else ""


class Sight:
    def __init__(self, app, port: int, access, chat: str, fit, load, inside=None, sleep=time.sleep) -> None:
        self.app, self.port, self.access, self.chat, self.fit, self.load, self.inside, self.sleep = app, port, access, chat, fit, load, inside, sleep
        self.home, self.did, self.changed = app.server.status().get("key") or "", False, False
        way, timed = access.opt("browser.model"), chat.startswith(timers.MARK)
        self.way = "off" if access.trial or chat.startswith("try") or timed and (way != "auto" or access.opt("browser.model_timed") is not True) else way      # nobody is there to be asked in a timed job
        access.looked, access.eyes_soon = False, self.soon

    def _want(self) -> str:
        try:
            want = wanted(self.app)
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return ""
        return "" if not want or want == self.app.server.status().get("key") or switcher._held(self.app, self.chat) else want

    def soon(self) -> bool:
        """Will a model that can see be there at the next step? Asked when the loaded one is blind (page_sight.py)."""
        return self.way in ("ask", "auto") and not self.did and bool(self._want())

    def __call__(self):
        if self.inside and not self.changed:
            yield from self.inside()
        if self.way not in ("ask", "auto") or self.did or not getattr(self.access, "looked", False):
            return
        if not (want := self._want()):
            return
        self.did = True                               # once in a reply, whatever comes of it
        model, quant = self.app.find_quant(want)
        label = f"{model['name']} \u00b7 {quant['quant']}"
        if self.way == "ask":
            yes = yield from approvals.wait({"summary": f"Load {label} to look at this website?", "detail": f"Loaded now: {self.app.server.status().get('label')}. Loading takes a minute or two, and it reads this job again. It stays until this answer is finished, then the one from before comes back. Deny: it goes on as it is.", "wait": self.access.opt("answers.wait")})
            if yes is not True or switcher._held(self.app, self.chat):
                return
        self.changed = yield from switcher.change(self.app, want, label, NAME, self.load, self.sleep)
        if room := usage.context_size(self.port):     # its window can be another size
            self.fit.s.window = room

    def back(self) -> None:
        """The reply is over: the model he had comes back, without waiting for it."""
        if self.changed and self.home and self.app.server.status().get("key") != self.home and not switcher._held(self.app, self.chat):
            try:
                self.load(self.home)
            except Exception:                         # it can be loaded by hand
                pass
        elif self.inside and not self.changed:
            self.inside.back()
