"""Pages General and Storage: starting with Windows (core/autostart.py), what takes up how much, deleting chats (core/storage.py)."""
from __future__ import annotations

from core import autostart, model_roles, storage, turns, which_copy


def auto_get(app, req):
    return autostart.view(app.base)


def auto_post(app, req):
    return autostart.put(app.base, req["body"].get("on") is True)


def get(app, req):
    return storage.view(app.base, app.models_dir())


def post(app, req):
    """{chats: [ids], only: "" | "thinking" | "steps"}, {older: days, only} or {tidy: "logs" | "cache"}."""
    b = req["body"]
    if b.get("tidy"):
        storage.tidy(app.base, str(b["tidy"]))
        return {**get(app, req), "gone": 0}
    ids = b["chats"] if isinstance(b.get("chats"), list) else storage.older(app.base, max(1, int(b["older"]))) if str(b.get("older") or "").isdigit() else []
    only = str(b.get("only") or "")
    if only not in ("", "thinking", "steps"):
        raise ValueError("Only the thinking, or only the tool steps.")
    n = storage.drop_chats(app.base, ids, only, turns.line())
    return {**get(app, req), "gone": n}


def best_get(app, req):
    from . import keep_testing
    return {"roles": model_roles.table(app.base), "folder": str(app.base / "config" / "model_roles"), "workshop": which_copy.workshop(app.base), "first": (keep_testing._store(app).load().get("roles") or [""])[0]}


def best_post(app, req):
    """{first: role}: its tests come next (only the workshop tests)."""
    from . import keep_testing
    if req["body"].get("first") not in [r["id"] for r in model_roles.roles(app.base)]:
        raise ValueError("There is no such role.")
    keep_testing.first(app, req["body"]["first"])
    return best_get(app, req)


ROUTES = {("GET", "/api/best"): best_get, ("POST", "/api/best"): best_post, ("GET", "/api/autostart"): auto_get, ("POST", "/api/autostart"): auto_post, ("GET", "/api/storage"): get, ("POST", "/api/storage"): post}
