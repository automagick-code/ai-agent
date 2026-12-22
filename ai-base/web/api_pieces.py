"""The Pieces page: the cards, checking without saving, saving with versions, a dry run, and starting a piece for real."""
from __future__ import annotations

import re

from core import cards as tool_cards
from core.pieces import cards as store
from core.pieces import compose, describe, look, ways

from . import api_lay


def _name(value) -> str:
    name = str(value or "")
    if not re.fullmatch(r"[A-Za-z][\w-]{1,80}", name):
        raise ValueError("There is no such piece.")
    return name


def _card(app, name) -> dict:
    card = store.all_cards(app.base).get(_name(name))
    if not card:
        raise ValueError(f"There is no piece called {name}.")
    return card


def _packs(app) -> list[dict]:
    try:
        from core import mcp
        return mcp.pack_specs(app.base)
    except Exception:                                 # a broken server never takes the page away
        return []


def page(app, req):
    """Everything that is drawn at once."""
    cards = store.all_cards(app.base)
    tool_cards.open_db(app.base)
    return dict(describe.facts(), pieces=[describe.view(c, cards) for c in cards.values()], tools=describe.tools(tool_cards.every(), _packs(app)))


def one(app, req):
    """One card, its old versions (newest first) and the fixes the app learned for it."""
    card = _card(app, req["query"].get("name"))
    learned = [{"way": key.split(":")[1], "tool": key.split(":", 2)[2], **value} for key, value in ways.learned(app.base).items() if key.split(":")[0] == card["name"]]
    return {"card": describe.view(card, store.all_cards(app.base)), "versions": store.versions(app.base, card["name"]), "learned": learned}


def _draft(body: dict) -> dict:
    card = body.get("card")
    if not isinstance(card, dict) or not isinstance(card.get("do"), dict):
        raise ValueError("Nothing to check.")
    return dict(card, **{"in": card.get("in") if isinstance(card.get("in"), dict) else {}})


def _look(app, card: dict) -> dict:
    cards = store.all_cards(app.base)
    out = {"card": describe.card_problems(card, cards), "wired": [], "problems": [], "extras": None}
    if "chain" in card["do"]:
        if describe.loops(card, cards):
            out["problems"] = [{"at": None, "path": "", "text": "A workflow cannot contain itself.", "fix": None}]
        else:
            out.update(look.look(card["do"]["chain"], cards, card["in"]))
    return out


def check(app, req):
    """Nothing is saved: {card: [{field, way, text}], problems: [{path, at, text, fix}] (look.py), wired, extras}."""
    return _look(app, _draft(req["body"]))


def save(app, req):
    """body: card, new (true = a piece of this name must not be there yet), replace (true = it may stand in for a built-in one)."""
    body = req["body"]
    card = _draft(body)
    seen = _look(app, card)
    wrong = [p["text"] for p in seen["card"]] + [(f"Piece {look.number(p['path'], card['do']['chain'])}: " if p["path"] else "") + p["text"] for p in seen["problems"]]
    if wrong:
        raise ValueError("Not saved yet:\n- " + "\n- ".join(wrong))
    name, mine = card["name"], store.own(app.base)
    if body.get("new") and name in mine:
        raise ValueError(f"You already have a piece called \"{describe.label(name)}\". Pick another name, or open that one and change it.")
    if name not in mine and describe.built_in(name) and not body.get("replace"):
        raise ValueError(f"\"{describe.label(name)}\" is a piece that came with the app. Pick another name, or say that yours takes its place.")
    kept = store.save(app.base, card)
    return {"card": describe.view(kept, store.all_cards(app.base)), "said": f"Saved as version {kept['version']}."}


def back(app, req):
    name = _name(req["body"].get("name"))
    kept = store.roll_back(app.base, name, int(req["body"].get("version") or 0))
    return {"card": describe.view(kept, store.all_cards(app.base)), "said": f"Back to version {int(req['body']['version'])} (saved as version {kept['version']})."}


def remove(app, req):
    name = _name(req["body"].get("name"))
    card = _card(app, name)
    users = [] if describe.built_in(name) else describe.used_by(name, store.own(app.base))      # also inside boxes
    if users:
        raise ValueError(f"\"{describe.label(name)}\" is used by: {', '.join(map(describe.label, users))}. Change those first.")
    store.remove(app.base, name)
    return {"said": f"\"{describe.label(name)}\" is taken out." + (" The one that came with the app counts again." if describe.built_in(name) else ""), "version": card["version"]}


def copy(app, req):
    """An own copy to change. Not saved yet: the page opens it in the editor."""
    cards = store.all_cards(app.base)
    card = _card(app, req["body"].get("name"))
    if "job" in card["do"]:
        raise ValueError("A whole job is fixed. Use it inside a workflow of your own instead, with pieces before or after it.")
    name = ("my_" + re.sub(r"[^a-z0-9]+", "_", re.sub(r"^my_", "", card["name"].lower())))[:36]
    free = next(n for n in [name, *(f"{name}_{i}" for i in range(2, 999))] if n not in cards)
    return {"card": dict({k: v for k, v in card.items() if k in ("about", "in", "out", "do", "fail", "careful", "out_ext")}, name=free), "from": card["name"]}


def dry(app, req):
    """What the driver would do for this message; nothing is run. body: card (a draft) or name, and message."""
    body = req["body"]
    message = " ".join(str(body.get("message") or "").split())
    card = _draft(body) if body.get("card") else _card(app, body.get("name"))
    if not message and ("chain" not in card["do"] or "what" in card["in"]):
        raise ValueError("Type an example of what you would ask for.")
    if body.get("card"):
        card["name"] = card.get("name") or "this_piece"
        seen = _look(app, card)
        if seen["problems"] or any(p["field"] not in ("name", "about") for p in seen["card"]):
            raise ValueError("First put right what is marked above.")
    text = describe.trigger(card, message)
    return {"message": text, "steps": describe.dry(card, text, store.all_cards(app.base))}


def run(app, req):
    """The real thing, for a saved own piece. Returns the chat message that starts it (the page sends it in a new chat, where questions can be
    answered). task true: it runs in the background instead, through the bench's start_task, with a log in logs/tasks."""
    body = req["body"]
    card = _card(app, body.get("name"))
    if card.get("by") in ("app", "tool"):
        raise ValueError("Put it in a workflow of your own first, and save that.")
    text = describe.trigger(card, body.get("message"))
    hit = compose.named(text, app.base)
    if not hit or hit["name"] != card["name"]:
        raise ValueError(f"These words start another piece ({describe.label(hit['name'])}). Change the name or the words that start it." if hit else "Give it a longer name: the app cannot find it by this one.")
    describe.dry(card, text, store.all_cards(app.base))       # says why when it cannot start from the chat
    if body.get("task"):
        from . import api_bench
        return dict(api_bench.start_task(app, {"name": card["name"], "message": text, "minutes": body.get("minutes"), "lock": body.get("lock", True)}), message=text)
    return {"message": text}


ROUTES = {("GET", "/api/pieces"): page, ("GET", "/api/pieces/card"): one, ("POST", "/api/pieces/check"): check, ("POST", "/api/pieces/save"): save,
          ("POST", "/api/pieces/back"): back, ("POST", "/api/pieces/remove"): remove, ("POST", "/api/pieces/copy"): copy, ("POST", "/api/pieces/dry"): dry,
          ("POST", "/api/pieces/run"): run, **api_lay.ROUTES}
