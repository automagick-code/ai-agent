"""The page panel of the Model hub (core/hubview.py). The panel asks for the next picture again and again; when it stops asking, the page rests.

Not a stream on purpose: a stream counts as a sign of life, and the app would never notice that its window was closed."""
from __future__ import annotations

from core import headless, hubbrowser, hubview


def _numbers(b: dict) -> tuple:
    return int(b.get("width", 900)), int(b.get("height", 600)), float(b.get("scale", 1))


def _mine(app, b: dict):
    view = hubview.of(app)
    if str(b.get("viewer", "")) != view.viewer or not view._here():
        raise ValueError("The page is no longer open here.")
    return view


def can(app, req):
    exe = hubbrowser.of(app).exe()
    return {"ok": bool(exe), "why": "" if exe else hubbrowser.NONE, "browser": headless.name()}


def show(app, req):
    b = req["body"]
    return hubview.of(app).open(str(b.get("url", "")), str(b.get("viewer", ""))[:60], *_numbers(b))


def look(app, req):
    b = req["body"]
    return hubview.of(app).poll(str(b.get("viewer", "")), int(b.get("frame", 0)), int(b.get("state", 0)))


def put(app, req):
    events = req["body"].get("events")
    return hubview.of(app).input(str(req["body"].get("viewer", "")), [e for e in events if isinstance(e, dict)] if isinstance(events, list) else [])


def go(app, req):
    """body: url, or act = back | forward | reload | stop."""
    b = req["body"]
    view = _mine(app, b)
    if b.get("url"):
        view.go(str(b["url"]))
    else:
        view.act(str(b.get("act", "")))
    return {"ok": True}


def resize(app, req):
    _mine(app, req["body"]).resize(*_numbers(req["body"]))
    return {"ok": True}


def selection(app, req):
    return {"text": _mine(app, req["body"]).selection()}


def hide(app, req):
    hubview.of(app).hide(str(req["body"].get("viewer", "")))
    return {"ok": True}


def forget(app, req):
    """Cookies, logins and stored pages of the panel's browser."""
    hubbrowser.of(app).forget()
    return {"ok": True}


ROUTES = {("GET", "/api/hub/page"): can, ("POST", "/api/hub/page/show"): show, ("POST", "/api/hub/page/look"): look, ("POST", "/api/hub/page/input"): put,
          ("POST", "/api/hub/page/go"): go, ("POST", "/api/hub/page/size"): resize, ("POST", "/api/hub/page/selection"): selection,
          ("POST", "/api/hub/page/hide"): hide, ("POST", "/api/hub/page/forget"): forget}
