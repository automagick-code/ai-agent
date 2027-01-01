"""What is being worked at right now (static/js/working.js): chats, and timed jobs, which have no chat in the list; also those whose time has come and that still wait, with what for. {stop: chat} ends one."""
from __future__ import annotations

from core import job_form, reach, timers, timers_owed, turns
from core.reqlog import log


def rows(app) -> list[dict]:
    out, jobs = [], None
    for r in turns.working():
        kind = "timer" if r["chat"].startswith(timers.MARK) else "phone" if r["chat"].startswith(reach.MARK) else "test" if r["chat"].startswith("try") else "chat"
        if kind == "timer":                           # its own name, not the first words of its order
            jobs = {str(e["id"]): e for e in timers.rows(app.base)} if jobs is None else jobs
            e = jobs.get(r["chat"][len(timers.MARK):].split("-")[0])
            r["name"], r["job"] = job_form.name(e) if e else "A timed job", r["chat"][len(timers.MARK):].split("-")[0]
            r["home"] = job_form.home(e) if e else ""
        out.append({**r, "kind": kind})
    return out + [{"chat": f"{timers.MARK}{w['id']}", "name": w["name"], "since": w["since"], "doing": w["why"], "state": "wait", "kind": "timer", "job": str(w["id"]), "home": w["home"]} for w in timers_owed.state(app.base)]


def get(app, req):
    """flying: requests the model works at in this moment, and who sent them."""
    flying = [i for i in log.items() if i["state"] == "running"]
    return {"rows": rows(app), "flying": len(flying), "who": list(dict.fromkeys(i["who"] or "Symphony" for i in flying))[:4]}


def post(app, req):
    chat = str(req["body"].get("stop") or "")
    if not turns.stop(chat) and not (chat.startswith(timers.MARK) and timers_owed.skip(app.base, chat[len(timers.MARK):])):
        raise ValueError("That is over already.")
    return get(app, req)


ROUTES = {("GET", "/api/working"): get, ("POST", "/api/working"): post}
