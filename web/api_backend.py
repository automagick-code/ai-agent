"""Page Models, Connections: the model server of another program (core/other_backend.py), and what another program has to know to use the model that is loaded here (core/apiproxy.py)."""
from __future__ import annotations

from core import other_backend, shared_model, which_copy
from . import api_chat


def get(app, req):
    try:
        port = api_chat.ensure_proxy(app)
    except Exception:
        port = None
    st = app.server.status()
    return {**other_backend.view(app.base), "workshop": which_copy.workshop(app.base), "mine": f"http://127.0.0.1:{port}/v1" if port else "", "state": st["state"], "label": st.get("label") or ""}


def post(app, req):
    """{look: address, key} or {on, address, key, model, ctx}, {mode: all, server or other}, {keep: name}, {load: name}, {drop: name}."""
    b = req["body"]
    if "look" in b:
        return other_backend.look(app.base, str(b["look"]), str(b.get("key") or ""))
    b = {k: v for k, v in b.items() if k != "sealed"}      # only a kept setup may bring a locked key
    if "keep" in b or "drop" in b:
        other_backend.keep(app.base, b["keep"]) if "keep" in b else other_backend.drop(app.base, str(b["drop"]))
        return get(app, req)
    if "load" in b:
        b = other_backend.load_kept(app.base, str(b["load"]))
    elif b.get("mode") in ("all", "server", "other"):
        b = {**b, "on": b["mode"] == "other", "mode": "server" if b["mode"] == "server" else ""}
    if which_copy.workshop(app.base) and b.get("on"):
        raise ValueError("The workshop uses the model of your own copy. Switch it on there.")
    was = other_backend.on(app.base)
    other_backend.put(app.base, b)
    now = other_backend.on(app.base)
    if now and not was and not app.server.status().get("borrowed"):
        app.server.stop()                             # one graphics card
    if was != now:
        app.server.lend(None)
        shared_model.step(app) if shared_model._last["on"] else None
        if not now:
            from . import api_control
            api_control.autoload(app)
    return get(app, req)


ROUTES = {("GET", "/api/backend"): get, ("POST", "/api/backend"): post}
