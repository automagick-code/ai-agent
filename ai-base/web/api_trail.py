"""The Plan panel beside the chat: shows how the job stands, takes his corrections."""
from __future__ import annotations

from core import trail_view


def trail_get(app, req):
    return {"plan": trail_view.shown(app.base, str(req["query"].get("chat", "")))}


def trail_post(app, req):
    b = req["body"]
    return {"plan": trail_view.send_fix(app.base, str(b.get("chat", "")), str(b.get("do", "")), b.get("item"), b.get("what", ""))}


ROUTES = {("GET", "/api/trail"): trail_get, ("POST", "/api/trail"): trail_post}
