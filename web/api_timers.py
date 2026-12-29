"""The clock's side of the app (core/timers.py): starts what is due in a chat of its own, and hands the page the list and the news."""
from __future__ import annotations

import threading
import time

from core import appdb, approvals, flows, guard, planner, reach, timers, watches


def _view(app) -> dict:
    return {"rows": [{"id": e["id"], "what": e["what"], "do": e["do"], "says": timers.says(e), "next": e["next"], "on": e.get("on", True), "ran": e.get("ran", 0), "command": e.get("command", ""), **({"url": e.get("url", ""), "seen": e.get("seen", [])[-60:], "missed": e.get("missed", 0), "limit": e.get("limit")} if e["do"] == "watch" else {}), "tell": (watches.TELLS if e["do"] == "watch" else timers.TELLS).get(e.get("tell"), ""), "then": e.get("then", ""), "folder": e.get("folder", ""), "phone": e.get("phone") is True} for e in timers.rows(app.base)],
            "watch": list(watches.TELLS.items()), "days": list(timers.DAYS), "workflows": planner.every_flow(app.base), "phone": reach.on()}


def get(app, req):
    appdb.open_db(app.base)
    return _view(app)


def post(app, req):
    """{add: {what, do, date, time, in_minutes, every, number, weekdays}}, {remove: id}, {switch: {id, on}}, {phone: {id, on}} (its result goes to his phone) or {now: id}."""
    b = req["body"]
    if b.get("daily") is True:                        # the job flow that took the place of the page "What it did"
        timers.add(app.base, {"what": f"Do the job flow \"{flows.ready_made(app.base)}\".", "do": "work", "weekdays": list(timers.DAYS), "time": "21:00"})
    elif isinstance(b.get("add"), dict):
        appdb.open_db(app.base)
        flow = next((f for f in planner.every_flow(app.base) if f["path"] == b["add"].get("workflow")), None)
        if b["add"].get("workflow") and not flow:
            raise ValueError("That workflow is not there any more.")
        timers.add(app.base, b["add"], folder=flow["folder"] if flow else "")
    elif "remove" in b:
        timers.remove(app.base, b["remove"])
    elif isinstance(b.get("switch"), dict):
        timers.change(app.base, b["switch"].get("id"), on=b["switch"].get("on") is True)
    elif isinstance(b.get("phone"), dict):
        timers.change(app.base, b["phone"].get("id"), phone=b["phone"].get("on") is True)
    elif "now" in b:
        timers.change(app.base, b["now"], now_=True)
    return _view(app)


def news(app, req):
    """had = what the page has put into its chats."""
    from . import api_waits
    api_waits._seen[0] = time.time()
    had = req["body"].get("had")
    return {"news": timers.news(app.base, [n for n in had if isinstance(n, int)] if isinstance(had, list) else (), req["body"].get("chats") if isinstance(req["body"].get("chats"), list) else None)}


def _work(app):
    def work(chat: str, message: str, before=()) -> str:
        from . import api_agent
        port = app.server.status().get("port")
        if not port:
            raise ValueError("no model is loaded")
        text, held = "", []
        guard.away(chat)                              # nobody is there: the security bot says yes to nothing
        try:
            for ev in api_agent.run(app, port, [*before, {"role": "user", "content": message}], None, chat):
                if ev.get("type") == "approve":           # nobody is there: no yes, no deed
                    held.append(str(ev.get("summary") or ev.get("title") or "something")[:200])
                    approvals.answer(str(ev.get("id")), False)
                elif ev.get("type") == "tool":
                    text = ""
                elif ev.get("type") == "content":
                    text += ev.get("text", "")
                elif ev.get("type") == "error":
                    raise ValueError(ev.get("message") or "the model stopped")
        finally:
            guard.away(chat, False)
        return (text.strip() or "It ended without a result.") + ("\n\nThis needed your yes, so it was not done: " + "; ".join(held) if held else "")
    return work


def _ready(app):
    def ready(most: float = 7200) -> None:
        from . import api_bench, api_control
        if getattr(app, "resting", False):            # the window is closed and the model was unloaded for it
            api_control.wake(app)
        end = time.monotonic() + most
        while time.monotonic() < end:
            if app.server.status().get("state") == "ready" and not api_bench._state["running"]:
                return
            time.sleep(5)
        raise ValueError("no model was free for two hours")
    return ready


def start(app) -> None:
    threading.Thread(target=timers.loop, args=(app, _work(app), _ready(app)), daemon=True).start()


ROUTES = {("GET", "/api/timers"): get, ("POST", "/api/timers"): post, ("POST", "/api/timers/news"): news}
