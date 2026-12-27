"""CHANGING THE MODEL FOR A KIND OF WORK (his word 12-26: only after everything else; OFF as it comes). At the start of a reply, never in the middle: the loaded model says in a word what kind of work it is, the table "Which for what" or his own choice says which model does that best, and it is loaded, after his yes or by itself.
It changes nothing when: it is off; the kind is none of those; nothing was compared yet; the best one is loaded; the model file is gone; another chat works or waits; the other copy of the app holds the card (shared_model.py); it is a test run or a timer.
His own choice: config/model_choice.json {role: key of a model, or "stay"}."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import approvals, live, model_roles, planner, shared_model, turns, which_copy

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
    return rows[0]["key"] if app.find_quant(rows[0]["key"]) else ""


def kind(base, port: int, job: str, ask=planner.ask) -> str:
    roles = model_roles.roles(base)
    ids = [r["id"] for r in roles]
    shape = {"type": "object", "additionalProperties": False, "required": ["kind"], "properties": {"kind": {"type": "string", "enum": [*ids, "none"]}}}
    got = json.loads(ask(port, ASK + "\n".join(f"- {r['id']}: {r['name']}. {r['about']}" for r in roles), job[:3000], shape, 300)["text"]).get("kind")
    return got if got in ids else ""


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
    old = now.get("key") or ""
    for key, says in ((want, label), (old, "the one before")):
        try:
            load(key)
        except Exception as exc:                      # the card is taken, the file is gone: said, and it goes on with what is there
            yield {"type": "tool", "name": "model", "detail": f"{says} could not be loaded", "ok": False, "result": str(exc)[:600]}
            if app.server.status().get("state") == "ready":
                return
            continue
        began = time.monotonic()
        while time.monotonic() - began < WAIT:
            st = app.server.status()
            if st.get("state") == "ready" and st.get("key") == key:
                yield {"type": "tool", "name": "model", "detail": f"{says} works now" + (f" ({name})" if key == want else ""), "ok": key == want, "result": f"{st.get('label')}, {time.monotonic() - began:.0f} seconds."}
                return
            if st.get("state") in ("error", "idle") and time.monotonic() - began > 3:
                break
            yield live.status(f"Loading {says}", time.monotonic() - began)
            sleep(1)
        yield {"type": "tool", "name": "model", "detail": f"{says} did not start", "ok": False, "result": str(app.server.status().get("message") or "")[:600]}
