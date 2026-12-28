"""Puts the settings the user ticked (from the model's page, web/api_modelpage.py) into the settings of one model."""
from __future__ import annotations

from core import configurator, flagcheck, page_rest
from core.command import quoted, split_custom


def _known(app, name: str) -> bool:
    """A flag this llama-server has and the app does not set itself: his tick is enough."""
    from .api_modelpage import specs
    flags = specs(app)
    return name.startswith("-") and flagcheck._norm(name) in flags and not page_rest.own(flags, name)


def configure_apply(app, req):
    from . import api as main
    key = str(req["body"].get("quant", ""))
    mc = app.model_config
    data = mc._data()
    scope = data.setdefault("quants", {}).setdefault(key, {})
    custom = split_custom(mc.get_value("custom", key) or "")
    ids = {e["id"]: e for e in main.ALL_CATALOG}
    chosen = req["body"].get("items") or []
    changed = False
    for item in chosen:
        name = str(item.get("key", ""))
        if item.get("kind") == "setting" and name in ids:
            scope[name] = main.clean(ids[name], item["value"])
        elif item.get("kind") == "custom" and (name in configurator.SAFE_EXTRA or name == "--ple" or _known(app, name)):
            if name in custom:
                i = custom.index(name)
                del custom[i:i + (2 if i + 1 < len(custom) and not custom[i + 1].startswith("-") else 1)]
            custom += [name] + ([str(item["value"])] if item.get("value") else [])
            changed = True
    mc._save(data)
    if changed:
        mc.set_value("custom", key, " ".join(quoted(t) for t in custom), main.ALL_CATALOG)
    return {"ok": True, "count": len(chosen)}


ROUTES = {("POST", "/api/configure/apply"): configure_apply}
