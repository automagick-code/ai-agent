"""CHANGING THE MODEL FOR A KIND OF WORK (his word 12-26: only after everything else; OFF as it comes). At the start of a reply, never in the middle: the loaded model says in a word what kind of work it is, the table "Which for what" or his own choice says which model does that best, and it is loaded, after his yes or by itself.
It changes nothing when: it is off; the kind is none of those; nothing was compared yet; the best one is loaded; the model file is gone; another chat works or waits; the other copy of the app holds the card (shared_model.py); it is a test run or a timer.
His own choice: config/model_choice.json {role: key of a model, or "stay"}."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import approvals, live, model_roles, planner, shared_model, turns, usage, which_copy

WAIT = 420                                            # seconds a big model may take
ASK = "What kind of work does the user's message ask for? Answer with the id of the one kind that fits clearly, or none (small talk, a short question, something that goes on with the work before, or unclear).\nKinds:\n"


def _file(base) -> Path:
    return Path(base) / "config" / "model_choice.json"


def choices(base) -> dict:
    try:
        return {str(k): str(v) for k, v in json.loads(_file(base).read_text(encoding="utf-8")).items() if v}
    except (OSError, ValueError, AttributeError):
        return {}


def choose(base, role: str, key: str) -> None:
    now = {**choices(base), role: key}
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps({k: v for k, v in now.items() if v}, indent=1), encoding="utf-8")
    temp.replace(file)


def best(app, role: str) -> str:
    """The model for this kind of work, "" = leave it as it is."""
    his = choices(app.base).get(role, "")
    if his:
        return "" if his == "stay" or "::" not in his or not app.find_quant(his) else his
    row = next((r for r in model_roles.table(app.base) if r["id"] == role), None)
    rows = [m for m in (row or {}).get("models", []) if not m["out"] and m["done"] * 2 >= len(row["tests"])]
    if len(rows) < 2:                                 # one alone was compared with nothing
        return ""
    now = app.server.status().get("key")
    if row.get("short") and now in [m["key"] for m in rows] and now not in rows[0]["over"]:      # not shown to be better than the loaded one: a minute of loading for nothing
        return ""
    return rows[0]["key"] if app.find_quant(rows[0]["key"]) else ""


def kind(base, port: int, job: str, ask=planner.ask) -> str:
    roles = [r for r in model_roles.roles(base) if r["id"] not in ("sight", "screen")]      # the eyes have a switch of their own (sight_switch.py)
    ids = [r["id"] for r in roles]
    shape = {"type": "object", "additionalProperties": False, "required": ["kind"], "properties": {"kind": {"type": "string", "enum": [*ids, "none"]}}}
    got = json.loads(ask(port, ASK + "\n".join(f"- {r['id']}: {r['name']}. {r['about']}" for r in roles), job[:3000], shape, 300)["text"]).get("kind")
    return got if got in ids else ""


STEPS = 2                                             # so many steps of that kind have to lie ahead, else loading takes longer than they do


def _held(app, chat: str) -> str:
    """Why the card is not free, "" = it is."""
    if any(c != chat for c in turns.line()):
        return "another chat works"
    st = app.server.status()
    if st.get("borrowed") and which_copy.workshop(app.base):
        return "the model belongs to the other copy"
    return ""


def before(app, port: int, access, chat: str, job: str, load, ask=planner.ask, sleep=time.sleep):
    """Generator, before the work begins. load(key): starts loading it. Nothing that goes wrong here may stop the reply."""
    way = access.opt("models.switch")
    if way not in ("ask", "auto") or access.trial or chat.startswith(("timer-", "try")) or not chat or len(job.split()) < 4 or _held(app, chat):
        return
    try:
        if not (role := (yield from live.call("Looking what kind of work it is", kind, app.base, port, job, ask))):
            return
        now, want = app.server.status(), best(app, role)
    except (OSError, ValueError, KeyError, StopIteration):
        return
    if not want or want == now.get("key"):
        return
    name = next(r["name"] for r in model_roles.roles(app.base) if r["id"] == role)
    model, quant = app.find_quant(want)
    label = f"{model['name']} · {quant['quant']}"
    if way == "ask":
        yes = yield from approvals.wait({"summary": f"Load {label} for this? It did best at: {name}.", "detail": f"Loaded now: {now.get('label')}. Loading takes about a minute, and what the loaded one has read of this chat is read again. Deny: it goes on as it is.", "wait": 60})
        if yes is not True or _held(app, chat):
            return
    yield from change(app, want, label, name, load, sleep)


def change(app, want: str, label: str, name: str, load, sleep=time.sleep):
    """Generator: loads it and waits; does it not start, the one before comes back. True = it works now."""
    old = app.server.status().get("key") or ""
    for key, says in ((want, label), (old, "the one before")):
        try:
            load(key)
        except Exception as exc:                      # the card is taken, the file is gone: said, and it goes on with what is there
            yield {"type": "tool", "name": "model", "detail": f"{says} could not be loaded", "ok": False, "result": str(exc)[:600]}
            if app.server.status().get("state") == "ready":
                return False
            continue
        began = time.monotonic()
        while time.monotonic() - began < WAIT:
            st = app.server.status()
            if st.get("state") == "ready" and st.get("key") == key:
                yield {"type": "tool", "name": "model", "detail": f"{says} works now" + (f" ({name})" if key == want else ""), "ok": key == want, "result": f"{st.get('label')}, {time.monotonic() - began:.0f} seconds."}
                return key == want
            if st.get("state") in ("error", "idle") and time.monotonic() - began > 3:
                break
            yield live.status(f"Loading {says}", time.monotonic() - began)
            sleep(1)
        yield {"type": "tool", "name": "model", "detail": f"{says} did not start", "ok": False, "result": str(app.server.status().get("message") or "")[:600]}
    return False


# ---------- in the middle of a job (his wish 12-27 23:14: one plans, one codes, then back) ----------
class Inside:
    """Looks before each turn whether the step that begins is another kind of work and another model does that better. Only between two steps, and only when enough of that work lies ahead: loading and reading again cost a minute or two each time."""

    def __init__(self, app, port: int, access, chat: str, fit, load, sleep=time.sleep) -> None:
        self.app, self.port, self.access, self.chat, self.fit, self.load, self.sleep = app, port, access, chat, fit, load, sleep
        self.home, self.at, self.no = app.server.status().get("key") or "", None, set()      # no: models he did not want in this job, or that did not start
        self.on = access.opt("models.switch") in ("ask", "auto") and not access.trial and not chat.startswith(("timer-", "try"))

    def ahead(self, role: str) -> int:
        """So many steps of this kind lie ahead, this one too, before another kind comes for which a model is set."""
        n = 0
        for c in (c for g in self.fit.s.walk.plan["goals"] for c in g.get("cards") or [] if not c.get("state")):
            kind_ = role_of(c.get("card") or "")
            if kind_ == role:
                n += 1
            elif kind_ and best(self.app, kind_):
                break
        return n

    def __call__(self):
        walk = getattr(self.fit.s, "walk", None)
        if not self.on or not walk or not getattr(walk, "plan", None):
            return
        here = self.fit.s.here
        if not here or here["id"] == self.at:
            return
        self.at = here["id"]
        role = role_of(walk.kind(here))
        want = best(self.app, role) if role else ""
        now = self.app.server.status()
        if not want or want == now.get("key") or want in self.no or _held(self.app, self.chat) or role not in choices(self.app.base) and self.ahead(role) < STEPS:
            return
        name = next(r["name"] for r in model_roles.roles(self.app.base) if r["id"] == role)
        model, quant = self.app.find_quant(want)
        label = f"{model['name']} · {quant['quant']}"
        if self.access.opt("models.switch") == "ask":
            yes = yield from approvals.wait({"summary": f"Load {label} for the next steps? It does best at: {name}.", "detail": f"Loaded now: {now.get('label')}. Afterwards the one from before comes back. Deny: it goes on as it is, and you are not asked again in this job.", "wait": 60})
            if yes is not True:
                self.no.add(want)
                return
        if not (yield from change(self.app, want, label, name, self.load, self.sleep)):
            self.no.add(want)
        if room := usage.context_size(self.port):     # its window can be another size
            self.fit.s.window = room

    def back(self) -> None:
        """The job is over: the model he had comes back, without waiting for it."""
        if self.on and self.home and self.app.server.status().get("key") != self.home and not _held(self.app, self.chat):
            try:
                self.load(self.home)
            except Exception:                         # it can be loaded by hand
                pass


def role_of(card: str) -> str:
    from .role_cards import KINDS
    return next((r for r, cards in KINDS.items() if card in cards), "")
