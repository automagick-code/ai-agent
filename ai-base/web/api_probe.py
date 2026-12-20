"""Tools page, tab Bench, part Probe: sends one saved prompt to the model many times and counts what it does (tasks/probe.py)."""
from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_state = {"running": False, "stop": False, "now": "", "summary": "", "folder": "", "error": ""}


def status(app, req):
    from tasks import probe
    with _lock:
        out = dict(_state)
    out["sets"] = probe.sets()
    if not out["summary"]:
        last = sorted((app.base / "logs" / "probe").glob("*/summary.md")) if (app.base / "logs" / "probe").is_dir() else []
        if last:
            out["summary"], out["folder"] = last[-1].read_text(encoding="utf-8"), str(last[-1].parent)
    return out


def start(app, req):
    from tasks import probe
    from web import api_bench
    body = req["body"]
    name = str(body.get("set") or "")
    if name not in probe.sets():
        raise ValueError("Pick a probe set.")
    with _lock:
        if _state["running"]:
            raise ValueError("A probe is already running.")
    if api_bench._state.get("running"):
        raise ValueError("The bench is running. Wait for it, or stop it first.")
    if app.server.status().get("state") != "ready":
        raise ValueError("No model is ready. Load one first.")
    why = api_bench._bench().stale(api_bench.LOADED)
    if why:
        raise ValueError(why)
    runs = max(1, min(int(body.get("runs") or 10), 50))
    out = app.base / "logs" / "probe" / (time.strftime("%Y-%m-%d_%H%M") + "_" + name)
    with _lock:
        _state.update(running=True, stop=False, now="starting", summary="", folder=str(out), error="")
    threading.Thread(target=_go, args=(app, probe, name, runs, out), daemon=True).start()
    return status(app, req)


def stop(app, req):
    with _lock:
        _state["stop"] = True
    return status(app, req)


def _go(app, probe, name, runs, out):
    def tell(text):
        with _lock:
            _state["now"] = text
    try:
        port = app.server.status()["port"]
        text = probe.run(port, name, runs, out, stop=lambda: _state["stop"], tell=tell)
        with _lock:
            _state["summary"] = text
    except Exception as exc:
        with _lock:
            _state["error"] = str(exc)
    finally:
        with _lock:
            _state.update(running=False, now="")


ROUTES = {("GET", "/api/probe"): status, ("POST", "/api/probe/start"): start, ("POST", "/api/probe/stop"): stop}
