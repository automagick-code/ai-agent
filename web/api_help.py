"""The manual for the window (core/help_pages.py, static/js/help.js)."""
from __future__ import annotations

from core import help_pages


def get(app, req):
    return {"pages": [{k: p[k] for k in ("id", "title", "opens", "text")} for p in help_pages.pages(app.base)], "settings": help_pages.settings(app.settings.load())}


ROUTES = {("GET", "/api/help"): get}
