"""The Pieces page: "What should it do?" The model lays the pieces (core/pieces/maker.workflow), in the background; the page asks how far it is.
Nothing is saved: the workflow is drawn on the page, to change, run or save."""
from __future__ import annotations

import logging
import re
import threading
import time

from core import agent_tools, closing, permissions
from core.pieces import cards as store
from core.pieces import maker

from . import api_speed

NO_MODEL = "No model is loaded, and I need one for this. Load one with the model button in the chat, then come back; what you typed stays here. Or click the pieces on the left yourself."
NOTHING = "The model did not come up with a workflow this time. Say it in other words, one thing after the other, and try again."
UNNAMED = "my_workflow"
_lock = threading.Lock()
_now = {"id": 0, "running": False, "since": 0.0, "card": None, "error": "", "change": False}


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
    card, error = None, ""
    try:
        made, wrong = maker.workflow(closing.deep_asker(port), wish, app.base, old, reply, _usable(app))
        rows = (made.get("do") or {}).get("chain") if made else None
        if rows:                                      # what does not fit yet is marked at its piece, with a button that puts it right
            card = {k: made.get(k) for k in ("name", "about", "in", "out", "do", "words") if made.get(k)}
            if old and old["name"] == UNNAMED:
                card["name"] = ""
            elif not old:
                card["name"] = free(app.base, made.get("name") or "")
        else:
            error = _why(wrong)
    except Exception as exc:
        logging.exception("laying the pieces failed")
        error = _why([f"the model gave no answer: {exc}"])
    with _lock:
        if _now["id"] == mine:                        # else: stopped, or a newer one runs
            _now.update(running=False, card=card, error=error)


def _why(wrong: list[str]) -> str:
    return "The model did not answer. Look in the chat if it is still working, then try again." if any("gave no answer" in w for w in wrong) else NOTHING


def free(base, name: str) -> str:
    """A name nobody has yet: price_watch, price_watch_2, ..."""
    name = re.sub(r"^[^a-z]+", "", name)[:36] if len(re.sub(r"^[^a-z]+", "", name)) > 3 else UNNAMED
    every = store.all_cards(base)
    return next(n for n in [name, *(f"{name}_{i}" for i in range(2, 999))] if n not in every)


def start(app, req):
    """body: wish (a new workflow), or card + reply (change this one). Or stop: true."""
    body = req["body"]
    if body.get("stop"):
        with _lock:
            _now.update(id=_now["id"] + 1, running=False, card=None, error="")
        return status(app, req)
    wish, reply, old = (" ".join(str(body.get(k) or "").split()) if k != "card" else body.get(k) for k in ("wish", "reply", "card"))
    if old is not None and not (isinstance(old, dict) and isinstance(old.get("do"), dict) and old["do"].get("chain")):
        raise ValueError("There is nothing to change yet.")
    if len(reply if old else wish) < 5:
        raise ValueError("Say in a few words what should be different." if old else "Say in a few words what it should do.")
    server = app.server.status()
    if server.get("state") != "ready":
        raise ValueError("The model is still loading. Try again in a moment." if server.get("state") in ("starting", "loading") else NO_MODEL)
    api_speed.refuse_while_busy(app)
    if old:
        old = dict(old, name=old.get("name") or UNNAMED, about=old.get("about") or "")
    with _lock:
        if _now["running"]:
            raise ValueError("I am still laying the pieces. One moment.")
        _now.update(id=_now["id"] + 1, running=True, since=time.monotonic(), card=None, error="", change=bool(old))
        mine = _now["id"]
    threading.Thread(target=_work, args=(app, mine, server["port"], wish or reply, old, reply if old else ""), daemon=True).start()
    return status(app, req)


def status(app, req):
    """{id, running, seconds, change, card, error}"""
    with _lock:
        out = {k: _now[k] for k in ("id", "running", "card", "error", "change")}
        out["seconds"] = int(time.monotonic() - _now["since"]) if _now["running"] else 0
    return out


ROUTES = {("POST", "/api/pieces/lay"): start, ("GET", "/api/pieces/lay"): status}
