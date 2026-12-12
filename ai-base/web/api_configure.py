"""Suggest settings for one model, then apply the ones the user ticked."""
from __future__ import annotations

from core import configurator, gguf, guide, research, unsloth, usage
from core.command import split_custom
from core.unsloth import _quote


def _saved(app, key: str) -> tuple[dict, list]:
    values: dict = {}
    for _name, layer in app.model_config.layers(key):
        values.update(layer)
    return values, split_custom(app.model_config.get_value("custom", key) or "")


def configure(app, req):
    """Nothing is changed here. With a model loaded, the model's own pages are read too."""
    from . import api as main
    key = str(req["body"].get("quant", ""))
    found = app.find_quant(key)
    if not found:
        raise ValueError("Pick a model on the left first.")
    model, quant = found
    facts, files = configurator.facts(model, quant), quant.get("helpers") or []
    ideas, note, read = [], "", []
    status = app.server.status()
    if model.get("source") != "hub":
        note = "This model has no Hugging Face page, so only your hardware was looked at."
    else:
        ideas, url = guide.ideas(model["id"])
        if ideas:
            read = [url]
        elif status["state"] != "ready":
            note = "No Unsloth guide was found. Load any model and press again to have it read the model's page."
        else:                                      # no guide: let the loaded model read the model page
            pages = research.gather(model["id"], files)
            read = [label for label, _text in pages]
            ctx = usage.context_size(status["port"]) or status.get("ctx") or 8192
            ideas = research.ideas(status["port"], pages, facts, files, ctx)
            if not ideas:
                note = "No settings were found on this model's pages."
    mtp_inside = gguf.has_mtp(quant["path"])
    ideas, no_mtp = configurator.fix_for_file(ideas, files, mtp_inside)
    ideas += research.draft_ideas(files, ideas)
    saved, custom = _saved(app, key)
    custom = split_custom(app.model_config.get_value("custom", "_all") or "") + custom
    off = configurator.moe(saved)
    if "draft-mtp" in str(saved.get("spec_type", "")) and not mtp_inside:
        no_mtp = True
        ideas = [i for i in ideas if i.get("flag") != "--spec-type" or "draft-mtp" not in str(i.get("value"))]
        if not any(i.get("flag") == "--spec-type" for i in ideas):
            ideas += research.draft_ideas(files, [])
    custom = split_custom(app.model_config.get_value("custom", "_all") or "") + custom
    proposals, rejected = configurator.check(off + ideas + configurator.hardware(facts, main.ALL_CATALOG),
                                             main.ALL_CATALOG, files, saved, custom)
    if no_mtp:
        note += (" This model file has no MTP helper, so draft-mtp is not used (it stops the model loading)."
                 " For MTP, download the version with MTP in its name from the Model Hub.")
        for p in proposals:
            if p["key"] == "spec_type" and "draft-mtp" in str(saved.get("spec_type", "")):
                p.update(tick=True, why="Your current draft-mtp cannot load with this file. " + p["why"])
    for p in proposals:
        if off and p["key"] == "cpu_moe":
            p.update(tick=True)
    return {"facts": facts, "proposals": proposals, "rejected": rejected, "read": read, "note": note}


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
        elif item.get("kind") == "custom" and (name in configurator.SAFE_EXTRA or name == "--ple"):
            if name in custom:
                i = custom.index(name)
                del custom[i:i + (2 if i + 1 < len(custom) and not custom[i + 1].startswith("-") else 1)]
            custom += [name] + ([str(item["value"])] if item.get("value") else [])
            changed = True
    mc._save(data)
    if changed:
        mc.set_value("custom", key, " ".join(_quote(t) for t in custom), main.ALL_CATALOG)
    return {"ok": True, "count": len(chosen)}


def unsloth_exact(app, req):
    """On: run exactly what Unsloth last ran for this model. Off: your settings again (they are kept)."""
    key = str(req["body"].get("quant", ""))
    found = app.find_quant(key)
    if not found:
        raise ValueError("Pick a model on the left first.")
    if req["body"].get("on"):
        app.model_config.set_value("exact", key, unsloth.exact(str(found[1]["path"])))
    else:
        app.model_config.clear_value("exact", key)
    return {"ok": True}


ROUTES = {("POST", "/api/configure/unsloth"): unsloth_exact, ("POST", "/api/configure"): configure, ("POST", "/api/configure/apply"): configure_apply}
