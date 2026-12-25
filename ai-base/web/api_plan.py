"""The Plan panel beside the chat: shows how the job stands, takes his clicks."""
from __future__ import annotations

from core import plan_view


def plan_get(app, req):
    return {"plan": plan_view.shown(app.base, str(req["query"].get("chat", "")))}


def plan_post(app, req):
    b = req["body"]
    return {"plan": plan_view.send_fix(app.base, str(b.get("chat", "")), str(b.get("do", "")), b.get("item"), b.get("what", ""))}


ROUTES = {("GET", "/api/plan"): plan_get, ("POST", "/api/plan"): plan_post}
