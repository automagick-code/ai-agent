"""Roles (switchable prompts), what the agent remembers, and the context settings."""
from __future__ import annotations

from core import configurator, lessons, permissions, roles, unsloth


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
    return dict(lessons.get(app.base), trim_at=int(s.get("trim_at") or 70), trim_mode=s.get("trim_mode") or "drop")


def memory_get(app, req):
    return _memory(app)


def memory_post(app, req):
    b = req["body"]
    if b.get("add_note"):
        lessons.add_note(app.base, b["add_note"])
    if b.get("delete"):
        lessons.delete(app.base, str(b["delete"].get("kind")), int(b["delete"].get("index", -1)))
    if "plan" in b:
        lessons.set_plan(app.base, str(b["plan"]))
    if "trim_at" in b:
        app.settings.update(trim_at=min(max(int(b["trim_at"]), 30), 95))
    if b.get("trim_mode") in ("drop", "summarize"):
        app.settings.update(trim_mode=b["trim_mode"])
    return _memory(app)


def configure(app, req):
    """Suggestions for one model on this computer (nothing is changed until Apply)."""
    from . import api as main
    found = app.find_quant(str(req["query"].get("quant", "")))
    if not found:
        raise ValueError("Pick a model on the left first.")
    try:
        tokens = unsloth.last_tokens(str(found[1]["path"]))
        note = ""
    except ValueError as exc:
        tokens, note = None, str(exc)
    out = configurator.suggest(found[0], found[1], main.ALL_CATALOG, tokens)
    return dict(out, note=note)


def configure_apply(app, req):
    from . import api as main
    key = str(req["body"].get("quant", ""))
    chosen = req["body"].get("items") or []
    mc = app.model_config
    data = mc._data()
    scope = data.setdefault("quants", {}).setdefault(key, {})
    custom = (mc.get_value("custom", key) or "").split()
    ids = {e["id"]: e for e in main.ALL_CATALOG}
    for item in chosen:
        if item.get("kind") == "setting" and item.get("key") in ids:
            scope[item["key"]] = main.clean(ids[item["key"]], item["value"])
        elif item.get("kind") == "custom" and str(item.get("key", "")).startswith("-"):
            if item["key"] in custom:
                i = custom.index(item["key"])
                del custom[i:i + (2 if i + 1 < len(custom) and not custom[i + 1].startswith("-") else 1)]
            custom += [item["key"]] + ([unsloth._quote(str(item["value"]))] if item.get("value") else [])
    mc._save(data)
    if custom:
        mc.set_value("custom", key, " ".join(custom), main.ALL_CATALOG)
    return {"ok": True, "count": len(chosen)}


ROUTES = {("GET", "/api/configure"): configure, ("POST", "/api/configure/apply"): configure_apply, ("GET", "/api/roles"): roles_get, ("POST", "/api/roles"): roles_post, ("GET", "/api/prompt/preview"): preview,
          ("GET", "/api/memory"): memory_get, ("POST", "/api/memory"): memory_post}
