"""A small Windows message when a long reply is done or waits for his Allow, and he is looking at something else (the page knows that, static/js/chat.js)."""
from __future__ import annotations

from core import options, timers


def post(app, req):
    """{title, text}"""
    if options.Options(app.settings.load())("notice.on") is True:
        clean = lambda k, most: " ".join(str(req["body"].get(k) or "").split())[:most]      # noqa: E731
        timers.toast(clean("title", 80) or "Local Agent", clean("text", 200))
    return {"ok": True}


ROUTES = {("POST", "/api/notice"): post}
