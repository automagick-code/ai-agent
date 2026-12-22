""""Read the model's page": the run settings written on a model's Hugging Face page, each with its line, for the user to approve.
Applying goes through /api/configure/apply, like the other suggestions."""
from __future__ import annotations

from pathlib import Path

from core import configurator, flagcheck, modelpage, modelpage_ask, research
from core.command import split_custom


def _specs(app) -> dict:
    prefix, cwd = app.server.launcher()
    return flagcheck.known(prefix, cwd, Path(app.base) / "config")[0]


def read(app, req):
    """body: quant, ask (true: the loaded model also says which entries fit). Changes nothing."""
    from web import api
    key = str(req["body"].get("quant", ""))
    found = app.find_quant(key)
    if not key or not found:
        raise ValueError("Pick a model first.")
    model, quant = found
    if model.get("source") != "hub":
        raise ValueError("This model has no Hugging Face page.")
    got = modelpage.read(model["id"], _specs(app))
    facts = configurator.facts(model, quant)
    note, picked, why = "", set(), ""
    if req["body"].get("ask") and modelpage_ask.usable(got["configs"]):
        status = app.server.status()
        if status["state"] != "ready":
            note = "No model is loaded, so nothing is chosen for you."
        else:
            answer = modelpage_ask.check_answer(research.ask_model(status["port"], modelpage_ask.question(got["configs"], facts), modelpage_ask.SYSTEM), got["configs"])
            picked, why = {c["id"] for c in answer["pick"]}, answer["why"]
            note = "The loaded model picked nothing." if not picked else ""
    saved: dict = {}
    for _name, layer in app.model_config.layers(key):
        saved.update(layer)
    custom = split_custom(app.model_config.get_value("custom", key) or "")
    out = []
    for c in got["configs"]:
        rows, _bad = configurator.check(modelpage.ideas(c), api.ALL_CATALOG, quant.get("helpers") or [], saved, custom)
        for r in rows:                                # memory and context belong to this PC: never ticked from a page
            group = modelpage.group(r["key"] if r["kind"] == "custom" else api.ALL_IDS[r["key"]]["flag"])
            r["tick"] = c["id"] in picked and group in ("sampling", "spec decoding", "template")
        shown = {r["key"] if r["kind"] == "custom" else api.ALL_IDS[r["key"]]["flag"] for r in rows}
        out.append({k: c[k] for k in ("id", "page", "label", "title", "kind")} | {
            "picked": c["id"] in picked, "proposals": rows if c["kind"] != "benchmark" else [],
            "settings": [dict(s, state="offered" if s["flag"] in shown and c["kind"] != "benchmark" else s["problem"] or "already so, or not changed from a page") for s in c["settings"]]})
    return {"pages": got["pages"], "configs": out, "note": note, "why": why, "facts": facts}


ROUTES = {("POST", "/api/modelpage"): read}
