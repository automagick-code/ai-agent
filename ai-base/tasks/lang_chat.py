"""The new way in the REAL chat: the same function the page calls (web/api_agent.run), several messages after each other, real model. Its own folder, its own memory database and clock: nothing of the user is touched.
Inbox: {"do": "compose", "set": "lang", "part": "chat", "only": [..], "use": {..}}."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from core import approvals, goals
from core.lang import clock, engine
from tasks import lang_fresh, lang_gate, lang_try

read = lang_fresh.read


class AppHere:
    """The app, with another folder for everything it keeps, and with the new way switched on."""

    def __init__(self, app, base: Path, settings: dict) -> None:
        self._app, self.base = app, base
        self.settings = type("S", (), {"load": staticmethod(lambda: settings), "update": staticmethod(lambda **k: None)})()

    def __getattr__(self, name):
        return getattr(self._app, name)


NOTES = lang_gate.JOBS["document"][1]
# name: (files, messages, look(w, replies) -> {what: is it so})
TALKS = {
    "talk": ({}, ["hi, who are you?", "tell me a joke about cats"], lambda w, r: {"it answers": all(len(x) > 10 for x in r), "no job was made of it": not any("Done." in x for x in r)}),
    "shorter": (NOTES, ["write a one page invitation for the parents out of notes.txt, call it invitation.md. dont mention the money", "make it a lot shorter, 40 words at most", "undo that", "what did i ask you to leave out?"],
                lambda w, r: {"no money": "230" not in read(w.root, "invitation.md"), "it was shorter, and undone": len(read(w.root, "invitation.md").split()) > 40, "it says that": bool(re.search(r"put back|undone|back|as it was", r[2], re.I)), "it knows": "money" in r[3].lower() or "230" in r[3]}),
    "and_rewe": (lang_fresh.BANK, ["how much did i spend at aldi in all the lists in bank?", "and at rewe?", "write both numbers into spent.txt"],
                 lambda w, r: {"aldi": bool(re.search(r"54[.,]45|42[.,]45", r[0])), "rewe": bool(re.search(r"120[.,]55", r[1])), "both in the file": bool(re.search(r"54[.,]45|42[.,]45", t := read(w.root, "spent.txt"))) and "120" in t}),
    "stop_it": ({"old/a.txt": "1", "old/b.txt": "2", "keep.txt": "3"}, ["is there anything in the folder old that i still need?", "ok, delete the folder old", "undo that"],
                lambda w, r: {"it was done": "Is this what you want" not in r[1] and "Done" in r[1], "back again": read(w.root, "old/a.txt") == "1" and read(w.root, "old/b.txt") == "2", "keep.txt": read(w.root, "keep.txt") == "3"}),
    "clock": ({}, ["remind me tomorrow at 7 in the morning to call the garage", "and every friday at 6 pm to put the bins out", "what is on the clock?", "forget 1", "what is on the clock?"],
              lambda w, r: {"first": "call the garage" in r[0] and "07:00" in r[0], "every friday": "Friday at 18:00" in r[1], "both are listed": "garage" in r[2] and "bins" in r[2], "one is gone": "garage" not in r[4] and "bins" in r[4], "it is kept": len(clock.rows(w.base)) == 1}),
    "later_unclear": ({}, ["remind me to water the plants", "every sunday at 10"], lambda w, r: {"it asked when": "?" in r[0], "it is on the clock": "Sunday at 10:00" in r[1], "plants": "plants" in r[1]}),
    "vague": (lang_fresh.INVOICE, ["fix it", "the invoice example. the total is wrong, 10 hours at 45 euros is 450, but i raised the price to 50"], lambda w, r: {"it asked": "?" in r[0], "500": "500" in read(w.root, "invoice_example.txt") + r[1]}),
}


def play(app, _ask, out: Path, only=(), stop=lambda: False, use=None) -> list[dict]:
    from web import api_agent
    rows = []
    os.environ["LOCAL_AGENT_QUIET"] = "1"             # no notes on his screen
    try:
        for name, (files, messages, look) in TALKS.items():
            if only and name not in only or stop():
                continue
            w, t0, replies, wrong = lang_try.world(app, files, programs=()), time.time(), [], ""
            base = out / f"{name}-app"
            (base / "config").mkdir(parents=True, exist_ok=True)
            w.base = base
            settings = {**app.settings.load(), "folders": [str(w.root)], "any_folder": False, "permissions": {}, "long_task": True, "projects_folder": str(w.root)}
            settings["agent"] = {**(settings.get("agent") or {}), **lang_try.STRICT, "lang.way": "new", "plan.on": True}
            here, chat, talk, trails = AppHere(app, base, settings), f"lang{int(time.time())}", [], []
            active = engine.active
            engine.active = lambda use=use: {**active(), **(use or {})}
            try:
                for text in messages:
                    talk.append({"role": "user", "content": text})
                    said = ""
                    for ev in api_agent.run(here, app.server.status()["port"], list(talk), None, chat):
                        if ev.get("type") == "approve":
                            approvals.answer(str(ev.get("id")), True)
                            trails.append(f"(asked for a yes: {str(ev.get('summary'))[:120]})")
                        elif ev.get("type") == "content":
                            said += ev.get("text", "")
                        elif ev.get("type") == "tool":
                            said = ""
                            trails.append(f"[{ev.get('name')}] {str(ev.get('result'))[:3000]}")
                        elif ev.get("type") == "error":
                            said += f"(ERROR {ev.get('message')})"
                    replies.append(said.strip())
                    talk.append({"role": "assistant", "content": said.strip()})
                    trails.append(f"HE: {text}\nIT: {said.strip()}\n")
                wrong = "; ".join(k for k, v in look(w, replies).items() if not v)
            except Exception as exc:
                wrong = f"BROKE: {type(exc).__name__}: {exc}"
            finally:
                engine.active = active
                goals.open_for(app.base, "")          # the memory points at the user's own database again
            rows.append({"name": name, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": len(messages), "trail": "\n".join(trails), "got": f"in {w.root}"})
            lang_try.report(out, "The new way in the real chat", rows)
    finally:
        os.environ.pop("LOCAL_AGENT_QUIET", None)
    return rows
