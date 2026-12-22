"""The Pieces page: "What should it do?" The model picks the steps (core/pieces/maker.workflow), in the background; the page asks how far it is.
Nothing is saved: the workflow is drawn on the page, to change, run or save."""
from __future__ import annotations

import logging
import re
import threading
import time

from core import agent_tools, closing, permissions
from core.pieces import cards as store
from core.pieces import maker, plan

from . import api_speed

NO_MODEL = "No model is loaded, and I need one for this. Load one with the model button in the chat, then come back; what you typed stays here. Or add the steps on the left yourself."
NOTHING = "The model did not come up with a workflow this time. Say it in other words, one thing after the other, and try again."
UNNAMED = "my_workflow"
_lock = threading.Lock()
_now = {"id": 0, "running": False, "since": 0.0, "made": None, "error": "", "change": False}


def _usable(app):
    """Only pieces whose tools are switched on (as PieceWork._piece_usable, before there is a job)."""
    try:
        access = permissions.Access(app)
        on = {s["function"]["name"] for s in agent_tools.specs(access.modes, access.opt)}
    except Exception:                                 # not known: offer all of them, a missing tool is said when it runs
        return None
    web = "web_search" in on
    return lambda card: web or not (card["do"].get("step") == "web" or card["do"].get("job") in ("research", "advise"))


def _work(app, mine: int, port: int, wish: str, old: dict | None, reply: str) -> None:
    out, error = None, ""
    try:
        cards = store.all_cards(app.base)
        rows, extra, back = plan.for_model(old["plan"], cards) if old else ([], {}, {})
        before = {"name": old["name"], "about": old["about"], "pieces": rows} if old else None
        made, wrong = maker.workflow(closing.deep_asker(port), wish, app.base, before, reply, _usable(app), short=True, extra=extra)
        chained = (made.get("do") or {}).get("chain") if made else None
        if chained:
            out = {"name": "" if old else free(app.base, made.get("name") or ""), "about": made.get("about") or "", "words": made.get("words") or [],
                   "plan": plan.from_model(chained, cards, back, old["plan"] if old else [])}
        else:
            error = _why(wrong)
    except Exception as exc:
        logging.exception("laying the pieces failed")
        error = _why([f"the model gave no answer: {exc}"])
    with _lock:
        if _now["id"] == mine:                        # else: stopped, or a newer one runs
            _now.update(running=False, made=out, error=error)


def _why(wrong: list[str]) -> str:
    return "The model did not answer. Look in the chat if it is still working, then try again." if any("gave no answer" in w for w in wrong) else NOTHING


def free(base, name: str) -> str:
    """A name nobody has yet: price_watch, price_watch_2, ..."""
    name = re.sub(r"^[^a-z]+", "", name)[:36] if len(re.sub(r"^[^a-z]+", "", name)) > 3 else UNNAMED
    every = store.all_cards(base)
    return next(n for n in [name, *(f"{name}_{i}" for i in range(2, 999))] if n not in every)


def start(app, req):
    """body: wish (a new workflow), or plan + reply (change this one; name, about as they are). Or stop: true."""
    body = req["body"]
    if body.get("stop"):
        with _lock:
            _now.update(id=_now["id"] + 1, running=False, made=None, error="")
        return status(app, req)
    wish, reply = (" ".join(str(body.get(k) or "").split()) for k in ("wish", "reply"))
    old = None
    if "plan" in body:
        from . import api_pieces
        old = {"plan": api_pieces._plan(body), "name": str(body.get("name") or "") or UNNAMED, "about": str(body.get("about") or "")}
        if not old["plan"]:
            raise ValueError("There is nothing to change yet.")
    if len(reply if old else wish) < 5:
        raise ValueError("Say in a few words what should be different." if old else "Say in a few words what it should do.")
    server = app.server.status()
    if server.get("state") != "ready":
        raise ValueError("The model is still loading. Try again in a moment." if server.get("state") in ("starting", "loading") else NO_MODEL)
    api_speed.refuse_while_busy(app)
    with _lock:
        if _now["running"]:
            raise ValueError("I am still working on it. One moment.")
        _now.update(id=_now["id"] + 1, running=True, since=time.monotonic(), made=None, error="", change=bool(old))
        mine = _now["id"]
    threading.Thread(target=_work, args=(app, mine, server["port"], wish or reply, old, reply if old else ""), daemon=True).start()
    return status(app, req)


def status(app, req):
    """{id, running, seconds, change, made: {name, about, words, plan}, error}"""
    with _lock:
        out = {k: _now[k] for k in ("id", "running", "made", "error", "change")}
        out["seconds"] = int(time.monotonic() - _now["since"]) if _now["running"] else 0
    return out


ROUTES = {("POST", "/api/pieces/lay"): start, ("GET", "/api/pieces/lay"): status}
