"""Projects for the chat page: which one this chat belongs to, a new one, its jobs, and going on with a job in this chat (core/project_jobs.py)."""
from __future__ import annotations

from pathlib import Path

from core import appdb, cards, chat_folder, chatstore, home, know, lessons, notes, permissions, planner, project_also, project_ask, project_jobs, project_shelf, project_tools, projects, pytest_offer, roadmap, steer


def _test(p: dict, test) -> bool:
    """Made in a test run: only shown while "Test run" is on."""
    return bool(p["root_path"] and test and test.resolve() in Path(p["root_path"]).resolve().parents)


def _view(app, chat: str) -> dict:
    trial = permissions.Access(app).trial
    now, test = projects._chats(app.base).get(chat), home.work(app.base, True)
    others = chat_folder.hidden(app.base, {c.get("id") for c in chatstore.load(app.base)}, chat)
    own = chat_folder.of(app.base, chat)
    return {"chat": chat, "trial": trial, "chat_folder": {"saved": bool(own.get("saved"))} if own and own["project"] == now else {"saved": project_ask.saved(app.base, now), "asks": True} if projects.get(now) else None, "helpers": chat_folder.helpers(app.base, now, permissions.Access(app)), "projects": [{"id": p["id"], "name": p["name"], "folder": p["root_path"] or "", "test": _test(p, test)} for p in projects.listing() if p["id"] not in others and (trial or p["id"] == now or not _test(p, test))], "now": now if projects.get(now) else None,
            "jobs": project_jobs.jobs(app.base, now, chat) if projects.get(now) else [], "kept": [{k: r[k] for k in ("name", "kind", "about", "at")} for r in project_shelf.rows(projects.get(now)["root_path"])] if projects.get(now) else [], "also": project_also.of(app.base, chat), "uses": project_also.own(app.base, chat), "tools": [{**t, "here": (mine or {}).get(t["name"], "")} for t in project_tools.names(permissions.Access(app).opt)] if projects.get(now) and (mine := project_tools.of(app.base, now)) is not None else [], "pytest": pytest_offer.view(app.base, projects.get(now)["root_path"]) if projects.get(now) else [], "can_make": bool(home.work(app.base)), "own": project_jobs.has_job(app.base, chat), "roadmap": roadmap.view(app.base, now if projects.get(now) else None, chat)}


def get(app, req):
    appdb.open_db(app.base)
    cards.open_db(app.base)
    return _view(app, str(req["query"].get("chat", ""))[:40])


def post(app, req):
    """{chat, project: id or null}, {chat, make: name}, {chat, take: other chat}, {chat, also: [ids]} or {chat, merge: {from, into}}."""
    b = req["body"]
    chat = str(b.get("chat", ""))[:40]
    if not chat:
        raise ValueError("Open a chat first.")
    if steer.busy(chat):
        raise ValueError("The model is working in this chat. Wait until it is done, or stop it.")
    appdb.open_db(app.base)
    if "look" in b:
        pass                                          # only the newest state
    elif "make" in b:
        name = " ".join(str(b["make"] or "").split())[:60]
        if not name:
            raise ValueError("Give the project a name.")
        if not planner.folder_for(app.base, name, chat, permissions.Access(app, chat).trial):
            raise ValueError("No folder could be made with this name.")
    elif "also" in b:
        project_also.put(app.base, chat, [int(i) for i in b["also"] if isinstance(i, int)])
    elif isinstance(b.get("merge"), dict):
        if steer.any_busy():
            raise ValueError("The model is working. Wait until it is done, then merge.")
        said = project_also.merge(app.base, b["merge"].get("from"), b["merge"].get("into"))
        return {**_view(app, chat), "said": said}
    elif isinstance(b.get("tool"), dict):
        project_tools.put(app.base, projects._chats(app.base).get(chat), str(b["tool"].get("name")), b["tool"].get("state") or None)
    elif "real" in b:
        said = project_also.for_real(app.base, b["real"])
        return {**_view(app, chat), "said": said}
    elif "take" in b:
        project_jobs.take(app.base, str(b["take"])[:40], chat)
    else:
        id_ = b.get("project")
        if id_ is not None and not projects.get(id_):
            raise ValueError("There is no such project.")
        projects.OfChat(app.base, chat, None)._put(id_)
    return _view(app, chat)


def know_get(app, req):
    """What is known about one project: page Jobs, Projects."""
    return know.of(app.base, int(req["query"].get("project") or 0))


def know_post(app, req):
    """{project, add: text} | {project, note|lesson: id, on|drop|everywhere}"""
    b = req["body"]
    appdb.open_db(app.base)
    id_ = b.get("project")
    if type(id_) is not int or not projects.get(id_):
        raise ValueError("There is no such project.")
    now = know.of(app.base, id_)
    if "add" in b:
        notes.add(app.base, b["add"], id_)
    elif any(x["id"] == b.get("note") for x in now["notes"]):
        if b.get("drop") is True:
            notes.remove(app.base, b["note"])
        else:
            notes.change(app.base, b["note"], **({"project": None} if b.get("everywhere") is True else {"on": b.get("on") is True}))
    elif any(x["id"] == b.get("lesson") for x in now["lessons"]):
        lessons.change(app.base, b["lesson"], **{k: b[k] for k in ("on", "drop", "everywhere") if k in b})
    else:
        raise ValueError("This one is gone.")
    return know.of(app.base, id_)


ROUTES = {("GET", "/api/projects/know"): know_get, ("POST", "/api/projects/know"): know_post, ("GET", "/api/projects"): get, ("POST", "/api/projects"): post}
