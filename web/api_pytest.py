"""The button "Install pytest for this project" (core/pytest_offer.py)."""
from __future__ import annotations

from core import pytest_offer


def post(app, req):
    """{home, python}: install it there. {home, no: true}: not for this project."""
    b = req["body"]
    home = str(b.get("home") or "")
    if b.get("no") is True:
        pytest_offer.no(app.base, home)
        return {"said": "Not installed. The button stays above the plan, under \"About this project\"."}
    return {"said": pytest_offer.install(app.base, home, str(b.get("python") or ""))}


ROUTES = {("POST", "/api/pytest"): post}
