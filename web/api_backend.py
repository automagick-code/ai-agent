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
    """{look: address, key} or {on, address, key, model, ctx}."""
    b = req["body"]
    if "look" in b:
        return other_backend.look(app.base, str(b["look"]), str(b.get("key") or ""))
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
