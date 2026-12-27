"""Page Chat, Roles: every role with its words and when it counts (core/role_cards.py). The main role: web/api_notes.py; models and tests for a kind of work: /api/best; who is asked outside: /api/outside."""
from __future__ import annotations

from core import role_cards, roles


def get(app, req):
    now = role_cards.load(app.base)
    return {**now, "main": roles.current(app), "kinds": list(role_cards.KINDS), "told_kinds": list(role_cards.TOLD), "cases": [{"id": k, "title": t, "about": a, "usual": u} for k, (t, a, u) in role_cards.CASES.items()],
            "tries_from": role_cards.TRIES[1], "tries_to": role_cards.TRIES[2]}


def post(app, req):
    role_cards.change(app.base, req["body"])
    return get(app, req)


ROUTES = {("GET", "/api/role-cards"): get, ("POST", "/api/role-cards"): post}
