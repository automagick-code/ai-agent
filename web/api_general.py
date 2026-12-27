"""Pages General and Storage: starting with Windows (core/autostart.py), what takes up how much, deleting chats (core/storage.py)."""
from __future__ import annotations

import time

from core import autostart, model_roles, storage, switcher, turns, which_copy
from core.store import JsonStore
from . import idle_tests

FRESH = {"query": {"fresh": "1"}}


def auto_get(app, req):
    return autostart.view(app.base)


def auto_post(app, req):
    return autostart.put(app.base, req["body"].get("on") is True)


def get(app, req):
    """At once what was counted last time ("at" says when); fresh=1 counts anew. Windows keeps no sizes of folders either, its own window counts them each time."""
    kept = JsonStore(app.base / "config" / "storage_sizes.json")
    if (req.get("query") or {}).get("fresh") != "1" and (old := kept.load()).get("kinds"):
        return old
    now = {**storage.view(app.base, app.models_dir()), "at": time.time()}
    kept.save(now)
    return now


def post(app, req):
    """{chats: [ids], only: "" | "thinking" | "steps"}, {older: days, only} or {tidy: "logs" | "cache"}."""
    b = req["body"]
    if b.get("tidy"):
        storage.tidy(app.base, str(b["tidy"]))
        return {**get(app, FRESH), "gone": 0}
    ids = b["chats"] if isinstance(b.get("chats"), list) else storage.older(app.base, max(1, int(b["older"]))) if str(b.get("older") or "").isdigit() else []
    only = str(b.get("only") or "")
    if only not in ("", "thinking", "steps"):
        raise ValueError("Only the thinking, or only the tool steps.")
    n = storage.drop_chats(app.base, ids, only, turns.line())
    return {**get(app, FRESH), "gone": n}


def best_get(app, req):
    from . import keep_testing
    return {"roles": model_roles.table(app.base), "chosen": switcher.choices(app.base), "here": [{"key": q["key"], "label": f"{m['name']} · {q['quant']}"} for m in app.get_scan()["models"] for q in m["quants"]], "folder": str(app.base / "config" / "model_roles"), "workshop": which_copy.workshop(app.base), "idle": idle_tests.view(app)["text"], "first": (keep_testing._store(app).load().get("roles") or [""])[0]}


def best_post(app, req):
    """{first: role}: its tests come next (only the workshop tests)."""
    from . import keep_testing
    if req["body"].get("role") in [r["id"] for r in model_roles.roles(app.base)]:      # {role, key}: his own choice; key "stay" or "" = the best of the tests
        key = str(req["body"].get("key") or "")
        if key not in ("", "stay") and not app.find_quant(key):
            raise ValueError("That model is not on this PC.")
        switcher.choose(app.base, req["body"]["role"], key)
        return best_get(app, req)
    if req["body"].get("first") not in [r["id"] for r in model_roles.roles(app.base)]:
        raise ValueError("There is no such role.")
    keep_testing.first(app, req["body"]["first"])
    return best_get(app, req)


def menu_get(app, req):
    return autostart.menu(app.base)


def menu_post(app, req):
    return autostart.menu(app.base, req["body"].get("on") is True)


ROUTES = {("GET", "/api/startmenu"): menu_get, ("POST", "/api/startmenu"): menu_post, ("GET", "/api/best"): best_get, ("POST", "/api/best"): best_post, ("GET", "/api/autostart"): auto_get, ("POST", "/api/autostart"): auto_post, ("GET", "/api/storage"): get, ("POST", "/api/storage"): post}
