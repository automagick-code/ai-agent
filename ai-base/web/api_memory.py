"""Roles (switchable prompts), what the agent remembers, and the context settings."""
from __future__ import annotations

from core import lessons, memo, permissions, roles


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
    """Exactly the system text the model receives."""
    return {"text": (roles.render(app) + "\n" + lessons.note(app.base)).strip()}


def _memory(app):
    s = app.settings.load()
    lessons.ensure_notes(app.base, permissions.default_folder(app.base))
    return dict(lessons.get(app.base), advanced=s.get("long_task") is True, trim_at=int(s.get("trim_at") or 70), trim_keep=int(s.get("trim_keep") or 15), trim_mode=s.get("trim_mode") or "drop",
                old=memo.old(app.base))


def memory_get(app, req):
    return _memory(app)


def memory_post(app, req):
    b = req["body"]
    if b.get("add_note"):
        said = lessons.add_note(app.base, b["add_note"])
        if said.startswith("Already"):
            return dict(_memory(app), said=said)
    if b.get("delete"):
        lessons.delete(app.base, str(b["delete"].get("kind")), int(b["delete"].get("index", -1)))
    if b.get("toggle"):
        lessons.toggle(app.base, str(b["toggle"].get("text", "")), b["toggle"].get("on") is True)
    if b.get("edit"):
        lessons.edit(app.base, str(b["edit"].get("kind")), int(b["edit"].get("index", -1)), str(b["edit"].get("text", "")))
    if b.get("pin"):
        lessons.pin(app.base, str(b["pin"].get("text", "")), b["pin"].get("on") is True)
    if b.get("cleanup"):
        found = lessons.cleanup(app.base, b["cleanup"] == "apply")
        if b["cleanup"] == "preview":
            return dict(_memory(app), preview=found)
    if b.get("restore"):
        memo.restore(int(b["restore"]))
    if "advanced" in b:
        app.settings.update(long_task=b["advanced"] is True)
    if "trim_at" in b:
        app.settings.update(trim_at=min(max(int(b["trim_at"]), 30), 95))
    if "trim_keep" in b:
        app.settings.update(trim_keep=min(max(int(b["trim_keep"]), 5), 60))
    if b.get("trim_mode") in ("drop", "summarize"):
        app.settings.update(trim_mode=b["trim_mode"])
    return _memory(app)


ROUTES = {("GET", "/api/roles"): roles_get, ("POST", "/api/roles"): roles_post, ("GET", "/api/prompt/preview"): preview,
          ("GET", "/api/memory"): memory_get, ("POST", "/api/memory"): memory_post}
