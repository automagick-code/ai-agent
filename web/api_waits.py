"""Stop here until ... (core/waits.py): what a step can wait for, setting it, and going on when it is so."""
from __future__ import annotations

import logging
import threading
import time

from core import appdb, chatstore, guard, permissions, plan_view, project_jobs, projects, timers, waiting, waits

log = logging.getLogger("web")
_seen = [0.0]                                         # when a page asked for news last: then the page sends "go on" itself
GO = "go on"


def folder_of(app, chat: str) -> str:
    """Where this chat works: names without a folder are meant there."""
    p = projects.get(projects._chats(app.base).get(chat))
    return (p or {}).get("root_path") or str(permissions.Access(app).roots[0])


def targets(app, req):
    appdb.open_db(app.base)
    return {"jobs": waits.targets(app.base, permissions.Access(app).trial)}


def mine(app, req):
    """Everything that waits for him, from all chats (static/js/waiting.js)."""
    return {"waiting": waiting.rows(app.base)}


def post(app, req):
    """{chat, item, kind, of, step, file, command, date, time, in_minutes}: the step turns red and waits."""
    b = req["body"]
    chat = str(b.get("chat", ""))[:40]
    appdb.open_db(app.base)
    v = plan_view.shown(app.base, chat)
    row = next((i for i in (v or {}).get("items", []) if i["id"] == b.get("item")), None)
    if not row or row["stands"] not in ("waiting", "open"):
        raise ValueError("This step is not open any more. Please look again.")
    waits.add(app.base, chat, row["id"], b, folder_of(app, chat))
    if not row["hold"]:
        plan_view.send_fix(app.base, chat, "hold", row["id"])
    from . import api_plan
    return api_plan.plan_get(app, {"query": {"chat": chat}})


def go(app, chat: str, why: str) -> None:
    """The chat goes on: by the page when one is open, else by the app."""
    old = next((c for c in chatstore.load(app.base) if c.get("id") == chat), None)
    if old and time.time() - _seen[0] < 45:
        guard.woken(chat)
        return timers.tell(app.base, chat, f"The wait is over: {why}.", "It goes on", go=GO)

    def work():
        try:
            from . import api_timers
            talk = [{"role": m["role"], "content": str(m.get("content") or "")} for m in (old or {}).get("messages") or [] if m.get("role") in ("user", "assistant") and str(m.get("content") or "").strip()]
            project_jobs.stays(app.base, chat)
            api_timers._ready(app)()
            text = api_timers._work(app)(chat, GO, talk)
            if old:                                   # a chat no page has (a test, a timer): nobody to tell
                timers.tell(app.base, chat, f"(The wait is over: {why}. It went on by itself.)\n\n{text}", "It went on", said=GO)
        except Exception as exc:
            log.exception("going on in %s", chat)
            timers.tell(app.base, chat, f"The wait is over: {why}. But it could not go on: {exc}. Write \"go on\".", "It could not go on")
    threading.Thread(target=work, daemon=True).start()


def start(app) -> None:
    def tell(chat: str, text: str) -> None:
        if any(c.get("id") == chat for c in chatstore.load(app.base)):
            timers.tell(app.base, chat, text, "A step waits")

    def loop():
        try:
            appdb.open_db(app.base)
        except Exception:
            log.exception("waits")
        waits.tick(app, lambda chat, why: go(app, chat, why), tell)
    threading.Thread(target=loop, daemon=True).start()


ROUTES = {("GET", "/api/waits"): targets, ("GET", "/api/waits/mine"): mine, ("POST", "/api/waits"): post}
