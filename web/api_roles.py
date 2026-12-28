"""Page Chat, Roles: every role with its words, the app's own text (core/role_texts.py) and when it counts (core/role_cards.py). Notes and long chats: web/api_notes.py; models and tests for a kind of work: /api/best; who is asked outside: /api/outside."""
from __future__ import annotations

from core import outside_text, role_cards, role_texts, roles


def get(app, req):
    role_texts.move(app)
    now = role_cards.load(app.base)
    return {**now, "main": roles.current(app), "kinds": list(role_cards.KINDS), "told_kinds": list(role_cards.TOLD), "cases": [{"id": k, "title": t, "about": a, "usual": u} for k, (t, a, u) in role_cards.CASES.items()],
            "own_texts": role_texts.listing(app.base), "ask_usual": outside_text.usual_ask(), "then_usual": outside_text.THEN, "tries_from": role_cards.TRIES[1], "tries_to": role_cards.TRIES[2]}


def post(app, req):
    b, made = req["body"], ""
    if b.get("op") == "text":                         # {id, text}: the app's own text, changed; "" = put back
        role_texts.put(app.base, str(b.get("id")), str(b.get("text") or ""))
    elif b.get("op") == "help_flow":                  # {case}: a job flow is made for it and chosen
        made = role_texts.flow_for(app.base, b.get("case"))
    else:
        role_cards.change(app.base, b)
    return {**get(app, req), "made": made}


ROUTES = {("GET", "/api/role-cards"): get, ("POST", "/api/role-cards"): post}
