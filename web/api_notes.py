"""The user's notes, a look at the start of a chat, and what happens when a chat gets long."""
from __future__ import annotations

from core import appdb, note_list, notes, projects, role_texts, roles


def preview(app, req):
    """The start of a new chat as the model receives it (a chat in a project gets that project's notes and sheet as well)."""
    return {"text": (roles.render(app) + "\n" + notes.block(app.base)).strip()}


def notes_get(app, req):
    """One list: ?project=ID = those of this project, else those for every project. elsewhere: how many more belong to single projects."""
    appdb.open_db(app.base)
    project = int(req["query"]["project"]) if (req.get("query") or {}).get("project") else None
    return {"notes": note_list.view(app.base, project), "elsewhere": sum(n["project"] is not None for n in note_list.view(app.base)) if project is None else 0, "projects": [{"id": p["id"], "name": p["name"]} for p in projects.listing()],
            "roles": role_texts.names(app.base), "broken": notes.broken(app.base)}


def _project(app, value) -> int | None:
    """null = all projects. Anything else must be a project that is there."""
    if value is None:
        return None
    appdb.open_db(app.base)
    if type(value) is not int or not projects.get(value):
        raise ValueError("There is no such project.")
    return value


def _roles(app, value) -> list[str]:
    """Those that are there; none = every chat."""
    return [r["id"] for r in role_texts.names(app.base) if r["id"] in (value if isinstance(value, list) else [])]


def notes_post(app, req):
    """{add: {text, when?, project, roles?}}, {change: {id, text?, when?, project?, roles?, on?, keep?}} or {remove: id}; list: the project whose list comes back."""
    b, said = req["body"], ""
    what = b.get("add") if isinstance(b.get("add"), dict) else b.get("change") if isinstance(b.get("change"), dict) else {}
    what = {k: what[k] for k in ("id", "text", "when", "project", "roles", "on", "keep") if k in what}
    if "project" in what:
        what["project"] = _project(app, what["project"])
    if "roles" in what:
        what["roles"] = _roles(app, what["roles"])
    if isinstance(b.get("add"), dict):
        note, new = note_list.add(app.base, what.get("text"), what.get("when"), what.get("project"), what.get("roles") or ())
        said = "" if new else f"Note {note['id']} says this already{'' if note['on'] else ' (it is switched off)'}."
    elif isinstance(b.get("change"), dict):
        note_list.change(app.base, what.pop("id", None), **what)
    elif "remove" in b:
        note_list.remove(app.base, b["remove"])
    return dict(notes_get(app, {"query": {"project": b.get("list")}}), said=said)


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


ROUTES = {("GET", "/api/prompt/preview"): preview,
          ("GET", "/api/notes"): notes_get, ("POST", "/api/notes"): notes_post,
          ("GET", "/api/long-chats"): long_get, ("POST", "/api/long-chats"): long_post}
