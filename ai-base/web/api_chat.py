"""System prompt routes, and the fixed API address with its request list."""
from __future__ import annotations

from core import apiproxy, chatstore, prompts, reqlog
from .api import ApiError


def prompt_get(app, req):
    return prompts.read_prompt(app.base, str(req["query"].get("quant", "")))


def prompt_post(app, req):
    b = req["body"]
    quant = str(b.get("quant", ""))
    text = b.get("text")
    if b.get("use_default"):
        prompts.use_default(app.base, quant)
    elif text is not None:
        if len(str(text)) > 100000:
            raise ApiError(400, "Prompt text exceeds 100000 characters")
        prompts.save_prompt(app.base, quant, str(text))
    return prompts.read_prompt(app.base, quant)


def _target(app):
    st = app.server.status()
    return st["port"] if st["state"] == "ready" else None


def ensure_proxy(app):
    """Start the pass-through if it is not running. Returns its port."""
    if app.proxy is None:
        try:
            app.proxy = apiproxy.start(lambda: _target(app), port=apiproxy.PORT)
        except OSError as exc:
            raise ApiError(409, f"Port {apiproxy.PORT} is already in use. Close the other copy of the app.") from exc
    return app.proxy.server_address[1]


def requests_get(app, req):
    port = ensure_proxy(app)
    from core import specstats
    return {"url": f"http://127.0.0.1:{port}/", "items": reqlog.log.items(), "spec": specstats.read(app.server.log_path)}


def request_one(app, req):
    number = str(req["query"].get("id", ""))
    return reqlog.log.one(int(number) if number.isdigit() else 0)


def chats_get(app, req):
    return {"chats": chatstore.load(app.base)}


def chats_post(app, req):
    b = req["body"]
    chats = b.get("chats", [])
    if not isinstance(chats, list):
        raise ApiError(400, "chats must be a list")
    chatstore.save(app.base, chats)
    return {"ok": True}


ROUTES = {
    ("GET", "/api/prompt"): prompt_get,
    ("POST", "/api/prompt"): prompt_post,
    ("GET", "/api/requests"): requests_get,
    ("GET", "/api/requests/one"): request_one,
    ("GET", "/api/chats"): chats_get,
    ("POST", "/api/chats"): chats_post,
}
