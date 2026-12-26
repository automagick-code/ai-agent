"""Projects for the chat page: which one this chat belongs to, a new one, its jobs, and going on with a job in this chat (core/project_jobs.py)."""
from __future__ import annotations

from core import appdb, home, permissions, planner, project_jobs, projects, steer


def _view(app, chat: str) -> dict:
    now = projects._chats(app.base).get(chat)
    return {"projects": [{"id": p["id"], "name": p["name"], "folder": p["root_path"] or ""} for p in projects.listing()], "now": now if projects.get(now) else None,
            "jobs": project_jobs.jobs(app.base, now, chat) if projects.get(now) else [], "can_make": bool(home.work(app.base)), "own": project_jobs.has_job(app.base, chat)}


def get(app, req):
    appdb.open_db(app.base)
    return _view(app, str(req["query"].get("chat", ""))[:40])


def post(app, req):
    """{chat, project: id or null}, {chat, make: name} or {chat, take: other chat}."""
    b = req["body"]
    chat = str(b.get("chat", ""))[:40]
    if not chat:
        raise ValueError("Open a chat first.")
    if steer.busy(chat):
        raise ValueError("The model is working in this chat. Wait until it is done, or stop it.")
    appdb.open_db(app.base)
    if "make" in b:
        name = " ".join(str(b["make"] or "").split())[:60]
        if not name:
            raise ValueError("Give the project a name.")
        if not planner.folder_for(app.base, name, chat, permissions.Access(app, chat).trial):
            raise ValueError("No folder could be made with this name.")
    elif "take" in b:
        project_jobs.take(app.base, str(b["take"])[:40], chat)
    else:
        id_ = b.get("project")
        if id_ is not None and not projects.get(id_):
            raise ValueError("There is no such project.")
        projects.OfChat(app.base, chat, None)._put(id_)
    return _view(app, chat)


ROUTES = {("GET", "/api/projects"): get, ("POST", "/api/projects"): post}
