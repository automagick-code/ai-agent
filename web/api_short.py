"""Page Models, Model management, "What each model is good at": the short tests (core/short) with their scores, the button, and the cases that were put aside."""
from __future__ import annotations

from core.short import bank, report, store

from . import api_bench, short_run


def get(app, req):
    who = short_run.model(app)
    ready = who["state"] == "ready"
    mine = api_bench._state["running"] and api_bench._state.get("part") == "short"
    left = {k: short_run.seconds_left(who["key"], [k]) for k in bank.KINDS if k not in bank.EYES or short_run.sees(app)} if ready and not mine else {}
    return {**report.view(), "model": who["label"] if ready else "", "key": who["key"] if ready else "", "left": left, "running": bool(mine), "busy": bool(api_bench._state["running"] and not mine), "now": api_bench._state["now"] if mine else "", "done": api_bench._state["done"], "total": api_bench._state["total"], "stopping": bool(mine and api_bench._state["stop"]), "error": api_bench._state["error"]}


def post(app, req):
    """{run: [kinds]} with the loaded model | {stop: true} | {back: case} | {off: case}."""
    b = req["body"]
    if b.get("stop") is True:
        if api_bench._state["running"] and api_bench._state.get("part") == "short":
            api_bench.stop(app, req)
    elif isinstance(b.get("run"), list):
        kinds = [k for k in bank.KINDS if k in b["run"]] or list(bank.KINDS)
        api_bench.start(app, {"body": {"part": "short", "only": kinds, "use": {"by_hand": True}}})
    elif (case := str(b.get("back") or b.get("off") or "")) in bank.all_():
        to, other = ("back", "off") if b.get("back") else ("off", "back")
        store.cases_file().change(lambda d: {to: sorted({*d[to], case}), other: [c for c in d[other] if c != case]})
    else:
        raise ValueError("There is no such test.")
    return get(app, req)


ROUTES = {("GET", "/api/short"): get, ("POST", "/api/short"): post}
