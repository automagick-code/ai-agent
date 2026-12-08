"""API routes. Each route is f(app, req) -> dict (or Stream). req = {'query': {...}, 'body': {...}}.

Raise ApiError(status, message) for expected failures; ValueError becomes a 400 automatically.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Iterator

from core import chat as chat_mod


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Stream:
    def __init__(self, events: Iterator[dict[str, Any]]) -> None:
        self.events = events


def _int(body: dict, key: str, lo: int, hi: int, default: int) -> int:
    value = body.get(key, default)
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a whole number between {lo} and {hi}.") from None
    if not lo <= number <= hi:
        raise ValueError(f"{key} must be between {lo} and {hi}.")
    return number


def state(app, req):
    exe = app.server_path()
    return {"server": app.server.status(), "models_dir": str(app.models_dir()),
            "server_path": exe, "server_found": bool(exe) and Path(exe).is_file()}


def models(app, req):
    scan = app.get_scan(refresh=req["query"].get("refresh") == "1")
    return dict(scan, last_loads=app.last_loads())


def load(app, req):
    b = req["body"]
    found = app.find_quant(str(b.get("model_key", "")))
    if not found:
        raise ApiError(404, "That model is not in the scanned list. Rescan and try again.")
    model, quant = found
    ctx = _int(b, "ctx", 256, 4_194_304, 8192)
    ngl = _int(b, "gpu_layers", 0, 999, 99)
    mmproj = quant["mmproj"] if b.get("use_mmproj") and quant.get("mmproj") else None
    extra = str(b.get("extra", "")).strip()
    if app.server.status()["state"] != "idle":
        app.server.stop()
    app.server.start(quant["path"], ctx, ngl, mmproj=mmproj, extra_args=extra, key=quant["key"],
                     label=f"{model['name']} · {quant['quant']}")
    app.remember_load(quant["key"], {"ctx": ctx, "gpu_layers": ngl, "use_mmproj": bool(mmproj), "extra": extra})
    return {"status": "starting"}


def stop(app, req):
    threading.Thread(target=app.server.stop, daemon=True).start()
    return {"status": "stopping"}


def chat(app, req):
    st = app.server.status()
    if st["state"] != "ready":
        raise ApiError(409, "No model is ready. Load one on the Models page.")
    messages = chat_mod.validate_messages(req["body"].get("messages"))
    max_tokens = int(app.settings.load().get("max_tokens") or 0) or None
    return Stream(chat_mod.stream_chat(st["port"], messages, max_tokens=max_tokens))


def log(app, req):
    return {"log": app.server.tail_log(80)}


def get_settings(app, req):
    return {"settings": app.settings.load(),
            "effective": {"models_dir": str(app.models_dir()), "server_path": app.server_path()}}


def save_settings(app, req):
    b = req["body"]
    models_dir = str(b.get("models_dir", "")).strip().strip('"')
    server_path = str(b.get("server_path", "")).strip().strip('"')
    if models_dir and not Path(models_dir).is_dir():
        raise ValueError("That models folder does not exist.")
    if server_path and not Path(server_path).is_file():
        raise ValueError("That llama-server file does not exist.")
    max_tokens = _int(b, "max_tokens", 16, 131072, 4096)
    app.settings.update(models_dir=models_dir, server_path=server_path, max_tokens=max_tokens)
    app.invalidate_scan()
    return get_settings(app, req)


def ping(app, req):
    app.presence.ping()
    return {"ok": True}


def closed(app, req):
    app.presence.closed()
    return {"ok": True}


def quit_app(app, req):
    threading.Thread(target=app.shutdown, daemon=True).start()
    return {"status": "closing"}


ROUTES = {
    ("GET", "/api/state"): state, ("GET", "/api/models"): models, ("POST", "/api/load"): load,
    ("POST", "/api/stop"): stop, ("POST", "/api/chat"): chat, ("GET", "/api/log"): log,
    ("GET", "/api/settings"): get_settings, ("POST", "/api/settings"): save_settings,
    ("GET", "/api/ping"): ping, ("POST", "/api/closed"): closed, ("POST", "/api/quit"): quit_app,
}
