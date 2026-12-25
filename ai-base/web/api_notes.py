"""Roles (switchable prompts), the user's notes, and what happens when a chat gets long."""
from __future__ import annotations

from core import appdb, notes, projects, roles


def roles_get(app, req):
    name = str(req["query"].get("name") or roles.current(app))
    return {"roles": roles.names(app.base), "current": roles.current(app), "name": name,
            "text": roles.read(app.base, name), "builtin": name in roles.SEED}


def roles_post(app, req):
    b = req["body"]
    name = str(b.get("name", "")).strip()
    if b.get("delete"):
        roles.reset_or_delete(app.base, name)
    elif b.get("text") is not None:
        if len(str(b["text"])) > 50000:
            raise ValueError("That prompt is too long.")
        roles.save(app.base, name, str(b["text"]))
    if b.get("select"):
        if name not in roles.names(app.base):
            raise ValueError("No such role.")
        app.settings.update(role=name)
    return roles_get(app, {"query": {"name": name if name in roles.names(app.base) else ""}})


def preview(app, req):
    """The start of a new chat as the model receives it (a chat in a project gets that project's notes and sheet as well)."""
    return {"text": (roles.render(app) + "\n" + notes.block(app.base)).strip()}


def notes_get(app, req):
    appdb.open_db(app.base)
    return {"notes": notes.listing(app.base), "projects": [{"id": p["id"], "name": p["name"]} for p in projects.listing()],
            "broken": notes.broken(app.base), "longest": notes.LONGEST, "room": notes.ROOM}


def _project(app, value) -> int | None:
    """null = all projects. Anything else must be a project that is there."""
    if value is None:
        return None
    appdb.open_db(app.base)
    if type(value) is not int or not projects.get(value):
        raise ValueError("There is no such project.")
    return value


def notes_post(app, req):
    """{add: {text, project}}, {change: {id, text?, project?, on?}} or {remove: id}."""
    b, said = req["body"], ""
    if isinstance(b.get("add"), dict):
        note, new = notes.add(app.base, b["add"].get("text"), _project(app, b["add"].get("project")))
        said = "" if new else f"Note {note['id']} says this already{'' if note['on'] else ' (it is switched off)'}."
    elif isinstance(b.get("change"), dict):
        what = {k: b["change"][k] for k in ("text", "project", "on") if k in b["change"]}
        if "project" in what:
            what["project"] = _project(app, what["project"])
        notes.change(app.base, b["change"].get("id"), **what)
    elif "remove" in b:
        notes.remove(app.base, b["remove"])
    return dict(notes_get(app, req), said=said)


def long_get(app, req):
    s = app.settings.load()
    return {"trim_at": int(s.get("trim_at") or 70), "trim_keep": int(s.get("trim_keep") or 15), "trim_mode": s.get("trim_mode") or "drop"}


def long_post(app, req):
    b = req["body"]
    if "trim_at" in b:
        app.settings.update(trim_at=min(max(int(b["trim_at"]), 30), 95))
    if "trim_keep" in b:
        app.settings.update(trim_keep=min(max(int(b["trim_keep"]), 5), 60))
    if b.get("trim_mode") in ("drop", "summarize"):
        app.settings.update(trim_mode=b["trim_mode"])
    return long_get(app, req)


ROUTES = {("GET", "/api/roles"): roles_get, ("POST", "/api/roles"): roles_post, ("GET", "/api/prompt/preview"): preview,
          ("GET", "/api/notes"): notes_get, ("POST", "/api/notes"): notes_post,
          ("GET", "/api/long-chats"): long_get, ("POST", "/api/long-chats"): long_post}
