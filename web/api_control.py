"""Sending a note to a working model, restarting the app, and loading the starred model at start."""
from __future__ import annotations

import json
import logging
import threading

from core import guard, job_runs, other_backend, pictures, steer, turns, which_copy
from . import api, api_working

log = logging.getLogger("web")


def note(app, req):
    text = str(req["body"].get("text", "")).strip()
    text = text if len(text) <= 20000 else "\n".join([text[:20000], *(m[0] for m in pictures.MARK.finditer(text, 19000))])
    chat = str(req["body"].get("chat", ""))[:40]
    if ok := bool(text) and steer.add(chat, text):
        guard.adds(chat, text.split("\n__NOTE__")[0])
        job_runs.event(chat, {"type": "said", "text": pictures.words(text.split("\n__NOTE__")[0]).strip() or "(a picture)"})      # written into a timed job that runs
    return {"ok": ok}


def _keep(app):
    return app.base / "config" / "relaunch.json"


def restart(app, req):
    """Close the app and start it again (new code is picked up). The same model comes back. {ask: true}: when a chat is at work it is only said, nothing is stopped."""
    if (req.get("body") or {}).get("ask") is True and (busy := api_working.rows(app)):
        return {"busy": len(busy), "who": [{k: r[k] for k in ("name", "kind", "since", "state")} for r in busy]}
    status = app.server.status()
    if status["state"] != "idle" and not status.get("borrowed"):
        _keep(app).parent.mkdir(parents=True, exist_ok=True)
        _keep(app).write_text(json.dumps({"quant": status.get("key", "")}), encoding="utf-8")
    app.restart = True
    threading.Timer(0.3, app.shutdown).start()     # let this answer reach the page first
    return {"status": "restarting"}


def autoload(app) -> None:
    """Load what was running before a restart, or else the starred model."""
    if which_copy.workshop(app.base):     # it uses his model; keep_testing loads one when his copy is closed
        return
    try:
        try:
            key = json.loads(_keep(app).read_text(encoding="utf-8"))["quant"]
            _keep(app).unlink()
        except (OSError, ValueError, KeyError):
            key = app.settings.load().get("starred", "")
        if key and not other_backend.on(app.base) and app.server.status()["state"] == "idle" and app.find_quant(key):
            api.load(app, {"body": {"quant": key}})
    except Exception:                     # a model that will not load must not stop the app
        log.exception("could not load the starred model")


def rest(app) -> None:
    """The window is closed, but a timer is set: the app stays, the model goes, so the graphics card is free."""
    app.resting = True
    status = app.server.status()
    if status["state"] != "idle" and not status.get("borrowed"):
        _keep(app).parent.mkdir(parents=True, exist_ok=True)
        _keep(app).write_text(json.dumps({"quant": status.get("key", "")}), encoding="utf-8")
        app.server.stop()
    log.info("no window, but a timer is set: the model is unloaded, the app stays")


def wake(app) -> None:
    app.resting = False
    autoload(app)


ROUTES = {("POST", "/api/chat/note"): note, ("POST", "/api/restart"): restart}
