"""Bench inbox: lets Claude (or anyone with access to the app's folder) run the bench, a probe or a restart without the window.
Requests are files in config/bench_inbox/*.json, taken in name order, one at a time:
    {"do": "restart"}                                         restarts the app (same model comes back); waits until nothing runs
    {"do": "bench", "tests": ["hard"], "mode": "driver", "runs": 1, "minutes": 40}
    {"do": "probe", "set": "rename_after_edits", "runs": 10}
A taken request moves to config/bench_inbox/done/ with its outcome added. Every 20 s the app writes config/bench_inbox/status.json:
when it started, the model's state, what runs now, the newest result folders. The model's own tools cannot write in config/,
so the model cannot start a bench itself."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

log = logging.getLogger(__name__)
EVERY = 20


def folder(app) -> Path:
    return Path(app.base) / "config" / "bench_inbox"


def _newest(path: Path) -> str:
    found = sorted(p for p in path.glob("*") if p.is_dir()) if path.is_dir() else []
    return str(found[-1]) if found else ""


def status(app) -> dict:
    from web import api_bench, api_probe
    server = app.server.status()
    return {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "app_started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(api_bench.LOADED)),
            "code_newer_than_app": api_bench._bench().stale(api_bench.LOADED), "model": server.get("state"), "model_key": server.get("key", ""),
            "bench": {k: api_bench._state.get(k) for k in ("running", "now", "done", "total", "folder", "error")},
            "probe": {k: api_probe._state.get(k) for k in ("running", "now", "folder", "error")},
            "last_bench": _newest(Path(app.base) / "logs" / "bench"), "last_probe": _newest(Path(app.base) / "logs" / "probe"),
            "waiting": sorted(p.name for p in folder(app).glob("*.json") if p.name != "status.json")}


def _finish(path: Path, req: dict, outcome: str) -> None:
    done = path.parent / "done"
    done.mkdir(exist_ok=True)
    (done / path.name).write_text(json.dumps(dict(req, outcome=outcome, at=time.strftime("%Y-%m-%d %H:%M:%S")), indent=1), encoding="utf-8")
    path.unlink()


def busy(app) -> bool:
    """A bench or probe runs, or requests wait in the inbox: the app must not quit for a missing window."""
    from web import api_bench, api_probe
    if api_bench._state.get("running") or api_probe._state.get("running"):
        return True
    try:
        return any(p.suffix == ".json" and p.name != "status.json" for p in folder(app).iterdir())
    except OSError:
        return False


def step(app) -> str:
    """One look at the inbox: takes the first request if it can run now. Returns what happened (for tests and the log)."""
    from web import api_bench, api_control, api_probe
    box = folder(app)
    box.mkdir(parents=True, exist_ok=True)
    try:
        (box / "status.json").write_text(json.dumps(status(app), indent=1), encoding="utf-8")
    except Exception:
        log.exception("bench inbox: could not write the status")
    waiting = sorted(p for p in box.glob("*.json") if p.name != "status.json")
    if not waiting:
        return "empty"
    if api_bench._state.get("running") or api_probe._state.get("running"):
        return "busy"
    path = waiting[0]
    try:
        req = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _finish(path, {}, f"not read: {exc}")
        return "bad"
    what = str(req.get("do") or "")
    if what == "restart":
        _finish(path, req, "restarting")
        api_control.restart(app, {"body": {}})
        return "restart"
    if what in ("bench", "probe"):
        if app.server.status().get("state") != "ready":
            return "waiting for the model"
        try:
            (api_bench.start if what == "bench" else api_probe.start)(app, {"body": req})
            _finish(path, req, "started")
            return what
        except ValueError as exc:
            _finish(path, req, f"refused: {exc}")
            return "refused"
    _finish(path, req, f"unknown request: {what!r}")
    return "unknown"


def loop(app) -> None:
    while True:
        try:
            step(app)
        except Exception:
            log.exception("bench inbox")
        time.sleep(EVERY)
