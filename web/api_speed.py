"""Settings page, part Speed: start, cancel and resume a speed test, use its result or go back; check the settings of the llama-server."""
from __future__ import annotations

import threading

from core import saved_fit, vram
from core.speed import report
from core.speed.session import KV, Tuner

_lock = threading.Lock()


def tuner(app) -> Tuner:
    """One per app, made when first asked for."""
    with _lock:
        got = getattr(app, "speed_tuner", None)
        if got is None:
            from web import api

            def reload(key: str) -> None:
                if app.find_quant(key):
                    api.load(app, {"body": {"quant": key}})
            got = app.speed_tuner = Tuner(app, api.ALL_CATALOG, reload)
        return got


def busy(app) -> bool:
    """True while a speed test runs (its trials load and unload models all the time)."""
    got = getattr(app, "speed_tuner", None)
    return bool(got and got.running())


def refuse_while_busy(app) -> None:
    if busy(app):
        raise ValueError("A speed test is running, and it needs the graphics card for itself. Cancel it under Models, Model management (it can go on later), or wait.")


def status(app, req):
    t = tuner(app)
    quant = str(req["query"].get("quant", ""))
    sid = t.now["sid"] if t.running() else None
    rows = [{k: s[k] for k in ("id", "quant", "ctx", "kv", "mode", "state", "created")} | {"headline": report.headline(s["report"]) if s["report"] else ""}
            for s in t.table.sessions(quant)]
    applied = t.table.before(quant) if quant else None
    return {"running": t.running(), "sid": sid, "now": t.now["text"], "since": t.now["since"], "stopping": t.running() and t._stop.is_set(),
            "error": t.now["error"], "sessions": rows, "kv": list(KV), "applied": applied["session"] if applied else None}


def view(app, req):
    got = tuner(app).view(int(req["query"].get("id") or 0))
    got["headline"] = report.headline(got["report"]) if got["report"] else ""
    return got


def start(app, req):
    """body: quant, ctx ("" = as set now), kv ("" = as set now), quick (true: about 10 minutes, plain auto plus the 3-4 most promising changes)."""
    from web import api_bench, api_modelpics
    api_modelpics.refuse_while_busy(app)
    if api_bench._state.get("running"):
        raise ValueError("A test with the model (the bench) is running. Wait for it, or stop it first.")
    b = req["body"]
    return {"id": tuner(app).start(str(b.get("quant") or ""), b.get("ctx") or "", str(b.get("kv") or ""), b.get("quick") is True)}


def start_quick(app, quant: str = "", ctx="", kv: str = "", quick: bool = True) -> int:
    """For web/bench_inbox.py: the short test, on the model that is loaded (or the starred one). Returns the test's number; the
    result lands in logs/speed/speed_<number>.md."""
    quant = quant or app.server.status().get("key") or app.settings.load().get("starred", "")
    return start(app, {"body": {"quant": quant, "ctx": ctx, "kv": kv, "quick": quick}})["id"]


def resume(app, req):
    from web import api_bench, api_modelpics
    api_modelpics.refuse_while_busy(app)
    if api_bench._state.get("running"):
        raise ValueError("A test with the model (the bench) is running. Wait for it, or stop it first.")
    return {"id": tuner(app).resume(int(req["body"].get("id") or 0))}


def cancel(app, req):
    tuner(app).cancel()
    return {"ok": True}


def use(app, req):
    return tuner(app).use(int(req["body"].get("id") or 0))


def back(app, req):
    return tuner(app).back(str(req["body"].get("quant") or ""))


def fresh(app, req):
    """body: quant, "" = all models. The memory-saving start counts again."""
    return tuner(app).fresh(str(req["body"].get("quant") or ""))


def flags(app, req):
    """Do the saved settings still work with the llama-server that is installed now?"""
    from web import api
    return saved_fit.view(app, api.ALL_CATALOG)


def drop(app, req):
    """One saved setting is taken away: only by his click."""
    from web import api
    b = req["body"]
    saved_fit.drop(app, api.ALL_CATALOG, str(b.get("bucket") or ""), str(b.get("key") or ""), b.get("id"))
    return saved_fit.view(app, api.ALL_CATALOG)


def card(app, req):
    with vram.Monitor(every=60) as m:
        pass
    return m.report()


ROUTES = {("GET", "/api/speed"): status, ("GET", "/api/speed/view"): view, ("POST", "/api/speed/start"): start, ("POST", "/api/speed/resume"): resume,
          ("POST", "/api/speed/cancel"): cancel, ("POST", "/api/speed/use"): use, ("POST", "/api/speed/back"): back, ("POST", "/api/speed/fresh"): fresh,
          ("GET", "/api/speed/flags"): flags, ("POST", "/api/speed/flags/drop"): drop, ("GET", "/api/speed/card"): card}
