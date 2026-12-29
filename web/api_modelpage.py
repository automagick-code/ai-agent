""""Read the model's page": the run settings written on a model's pages, each with where it stands, for the user to approve.
Applying goes through /api/configure/apply, like the other suggestions."""
from __future__ import annotations

import time
from pathlib import Path

from core import configurator, flagcheck, hubbrowser, llama_builds, modelpage, modelpage_ask, page_guides, page_rest, pagebook, research
from core.command import split_custom
from web import api_modelpics

ALSO = frozenset({"ctx_size", "reasoning", "reasoning_effort", "reasoning_budget", "reasoning_preserve"})     # shown for approval, never ticked by itself
KEEP = 1800            # seconds a page that was read stays good


def specs(app) -> dict:
    prefix, cwd = app.server.launcher()
    return flagcheck.known(prefix, cwd, Path(app.base) / "config")[0]


def kept(app, key: str, url: str):
    """The pages as they were read a moment ago, with what the pictures gave since."""
    at, name, book = getattr(app, "page_book", (0.0, None, None))
    return book if name == (key, url) and time.monotonic() - at < KEEP else None


def _why(setting: dict, shown: set, kind: str, bad: list[str]) -> str:
    if kind == "benchmark":
        return "used to measure a score"
    if setting["flag"] in shown:
        return "offered"
    said = next((b.split(": ", 1)[1] for b in bad if b.startswith(setting["flag"] + " ") and ": " in b), "")
    return setting["problem"] or said or "already so, or not changed from a page"


def read(app, req):
    """body: quant, url (a page the user is looking at), ask (true: the loaded model also says which sets fit), again (the pages were read
    already; show them with what the pictures gave), parents (false: only its own page, not those of the models it is built on). Changes nothing."""
    from web import api
    b = req["body"]
    key, url = str(b.get("quant", "")), str(b.get("url", ""))
    found = app.find_quant(key)
    if not key or not found:
        raise ValueError("Pick a model first.")
    model, quant = found
    if model.get("source") != "hub":
        raise ValueError("This model has no Hugging Face page.")
    flags = specs(app)
    book = kept(app, key, url) if b.get("ask") or b.get("again") else None
    if book is None:
        browser = hubbrowser.of(app)
        book = pagebook.gather(model["id"], flags, browser if browser.exe() else None, url, guide=page_guides.fetch, file=quant.get("quant") or "", **({} if b.get("parents", True) else {"parents": False}))
        if not browser.exe():
            book.notes.append("Only the text file of the page was read, without pictures: " + hubbrowser.NONE)
        app.page_book = (time.monotonic(), (key, url), book)
    facts = configurator.facts(model, quant)
    note, picked, why = "", set(), ""
    written = [c for c in book.configs if not c.get("picture") and (c.get("guide") or {"clear": True})["clear"]]       # what was read from a picture is for the user's eye, not for the model
    if b.get("ask") and modelpage_ask.usable(written):
        status = app.server.status()
        if status["state"] != "ready":
            note = "No model is loaded, so nothing is chosen for you."
        else:
            answer = modelpage_ask.check_answer(research.ask_model(status["port"], modelpage_ask.question(written, facts), modelpage_ask.SYSTEM), written)
            picked, why = {c["id"] for c in answer["pick"]}, answer["why"]
            note = "The loaded model picked nothing." if not picked else ""
    saved: dict = {}
    for _name, layer in app.model_config.layers(key):
        saved.update(layer)
    custom = split_custom(app.model_config.get_value("custom", key) or "")
    out = []
    for c in book.configs:
        rows, bad = configurator.check(modelpage.ideas(c), api.ALL_CATALOG, quant.get("helpers") or [], saved, custom, ALSO)
        for r in rows:                                # memory and context belong to this PC: never ticked from a page; a picture is for the user's eye
            group = modelpage.group(r["key"] if r["kind"] == "custom" else api.ALL_IDS[r["key"]]["flag"])
            r["tick"] = c["id"] in picked and group in ("sampling", "spec decoding", "template") and not c.get("picture")
        if c.get("guide") and not c["guide"]["clear"]:      # shown, not offered: he may still tick it himself
            rows, bad = [], [f"{s['flag']} : {c['guide']['why']}" for s in c["settings"]]
        shown = {r["key"] if r["kind"] == "custom" else api.ALL_IDS[r["key"]]["flag"] for r in rows}
        if "--cache-type-k" in shown:                 # one setting of the app stands for both
            shown.add("--cache-type-v")
        reason = lambda s: _why(s, shown if c["kind"] != "benchmark" else set(), c["kind"], bad)                  # noqa: B023, E731
        others, have = page_rest.rows(c, shown if c["kind"] != "benchmark" else set(), flags, api.ALL_CATALOG, saved, reason) if c["kind"] != "info" else ([], set())
        out.append({k: c.get(k) for k in ("id", "page", "label", "title", "kind", "url", "picture", "parent", "guide")} | {
            "picked": c["id"] in picked, "proposals": rows if c["kind"] != "benchmark" else [], "others": others,
            "settings": [dict(s, state=_why(s, shown, c["kind"], bad), box=s["flag"] in have) for s in c["settings"]]})
    lacks = list(dict.fromkeys(s["flag"] for c in book.configs if c["kind"] == "command" for s in c["settings"] if s["problem"].startswith("this llama-server does not have")))
    server = llama_builds.who_has(app.base, app.server_path(), lacks[:8])
    return {"pages": book.pages, "missed": book.missed, "configs": out, "note": note, "notes": [*book.notes, *([server] if server else [])], "why": why, "facts": facts, "says": book.says,
            "pictures": [{k: p[k] for k in ("name", "alt", "heading", "page")} for p in book.pictures],
            "readers": api_modelpics.offer(app) if book.pictures else None}


ROUTES = {("POST", "/api/modelpage"): read, **api_modelpics.ROUTES}
