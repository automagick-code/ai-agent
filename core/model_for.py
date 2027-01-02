"""A MODEL OF ITS OWN FOR ONE JOB OR ONE FLOW (his word 01-01 13:25). He chooses it at the timed job (timers.json, "model") or at the job flow (model_choice.json, "flow:NAME"). Loaded before the work begins, kept to its end, then the one from before comes back.
His choice is the switch: it counts also when "Switch models by role" is off. The job comes before the flow, the flow before the role; while it counts, nothing changes by role (switcher.py). Another model for the eyes still may (sight_switch.py).
Is the card not free or the file gone, the work goes on with the loaded model and says so."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import flows, pictures, project_jobs, switcher, timers

LATER = 7200                                          # so long it waits for other chats before the model from before comes back


def of_flow(base, name: str) -> str:
    return switcher.choices(base).get(f"flow:{name}", "") if name else ""


def _flow_of(base, text: str) -> tuple[str, str]:
    return next(((key, f"the job flow {f['name']}") for f in flows.named(base, text) if (key := of_flow(base, f["name"]))), ("", ""))


def chosen(base, chat: str, messages: list) -> tuple[str, str]:
    """(key of the model, what it was chosen for), ("", "") = nothing was chosen. messages: the chat; a flow that is still open counts for his later messages too."""
    if e := timers.of(base, chat):
        if e.get("model"):
            return e["model"], "this job"
        stem = Path(str(e.get("workflow") or "").replace("\\", "/")).stem
        return (of_flow(base, stem), f"the job flow {stem}") if of_flow(base, stem) else _flow_of(base, str(e.get("what") or ""))
    said = [pictures.words(str(m.get("content", ""))) for m in messages if m.get("role") == "user"]
    if not said or not any(k.startswith("flow:") for k in switcher.choices(base)):
        return "", ""
    if (got := _flow_of(base, said[-1]))[0]:
        return got
    return next((got for text in reversed(said[:-1]) if (got := _flow_of(base, text))[0]), ("", "")) if project_jobs.has_job(base, chat) else ("", "")


class Given:
    """before() in front of the work, back() after it. on: a model was chosen here, whether it could be loaded or not."""

    def __init__(self, app, access, chat: str, messages: list, load, sleep=time.sleep) -> None:
        self.app, self.chat, self.load, self.sleep = app, chat, load, sleep
        self.home = self.works = ""
        self.picture = bool(messages) and bool(pictures.MARK.search(str(messages[-1].get("content", ""))))
        self.key, self.why = ("", "") if access.trial or not chat or chat.startswith("try") else chosen(app.base, chat, messages)
        self.on = bool(self.key)

    def before(self):
        now = self.app.server.status()
        if not self.on or self.key == now.get("key"):
            return
        found = self.app.find_quant(self.key)
        label = f"{found[0]['name']} \u00b7 {found[1]['quant']}" if found else self.key.split("::")[0]
        held = "it is not on this PC any more" if not found else "it can not see your picture" if self.picture and not found[1].get("mmproj") else switcher._held(self.app, self.chat)
        if held:
            yield {"type": "tool", "name": "model", "detail": f"{label} was not loaded: {held}", "ok": False, "result": f"You chose it for {self.why}. It goes on with {now.get('label') or 'the loaded one'}."}
            return
        home = now.get("key") or ""
        if (yield from switcher.change(self.app, self.key, label, self.why, self.load, self.sleep)):
            self.home, self.works = home, self.key

    def back(self) -> None:
        """The model from before, without waiting for it. Does another chat work with the card, then after that. Did he load another one himself, it stays."""
        if self.home and not self._home():
            threading.Thread(target=self._later, daemon=True).start()

    def _home(self) -> bool:
        """True = nothing is left to do."""
        if self.app.server.status().get("key") != self.works:
            return True
        if switcher._held(self.app, self.chat):
            return False
        try:
            self.load(self.home)
        except Exception:                             # it can be loaded by hand
            pass
        return True

    def _later(self) -> None:
        end = time.monotonic() + LATER
        while time.monotonic() < end and not self._home():
            self.sleep(5)
