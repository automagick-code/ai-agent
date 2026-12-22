"""The Pieces page: the cards, checking without saving, saving with versions, a dry run, and starting a piece for real."""
from __future__ import annotations

import re

from core import cards as tool_cards
from core.pieces import cards as store
from core.pieces import compose, describe, insides, look, piece_words, plan, twelve, ways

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
    return dict(describe.facts(), **_shown(cards), pieces=[describe.view(c, cards) for c in cards.values()], tools=describe.tools(tool_cards.every(), _packs(app)))


def _shown(cards: dict) -> dict:
    """The left side: the short list by group, the two "repeat" boxes, and the user's own tools and workflows; each with what it really does."""
    def big(name):
        title, short, when, example, start, icon = piece_words.WORDS[name]
        rows = plan.unfold([{"use": name, "what": start}], cards)
        return {"name": name, "title": title, "short": short, "when": when, "example": example, "start": start, "icon": icon, "lines": insides.of_rows(rows, cards), "gives": insides.gives(rows, cards)}

    def loop(name):
        title, short, when, icon = piece_words.LOOPS[name]
        yes = name.endswith("yes")
        return {"name": name, "title": title, "short": short, "when": when, "icon": icon, "gives": "what the steps in it made" + (", with your yes" if yes else ", tested"), "lines": [
            {"who": "", "text": "Does the steps that you put into it."}, {"who": "you", "text": "You look at it: is it right?"} if yes else {"who": "app", "text": insides.RUNS},
            {"who": "", "again": True, "text": f"{'Not yes' if yes else 'Not right'} yet? It does the steps again, up to 3 times. Then it asks you how to go on."}]}
    groups = [{"title": title, "cards": [big(n) for n in names] + ([loop(n) for n in piece_words.LOOPS] if title == "Repeat" else [])} for title, names in twelve.GROUPS]
    return {"big": groups, "mine": [_mine(c, cards) for c in cards.values() if c.get("by") != "app"]}


def _mine(card: dict, cards: dict) -> dict:
    do, name = card["do"], card["name"]
    kind = "workflow" if "chain" in do else "tool" if "tool" in do else "step"
    way = (do.get("tool") or [{}])[0]
    pack = name.split("__")[0] if card.get("by") == "tool" and "__" in name else ""
    lines = insides.of_rows([{"use": name, "what": "{what}"}], cards)
    return {"name": name, "title": piece_words.title_of(name), "short": card["about"] if kind != "tool" else "", "when": card["about"], "kind": kind, "own": card.get("by") != "tool", "pack": pack, "start": "{what}" if "what" in card["in"] else "", "example": "",
            "icon": {"workflow": "flow", "tool": "tool"}.get(kind, "make"), "lines": lines, "gives": insides.gives([{"use": name}], cards),
            "runs": insides.blanks((way.get("args") or {}).get("command") or (f"{pack}: {name.split('__')[-1]}" if pack else way.get("tool") or "")) if kind == "tool" else ""}


def look_plan(app, req):
    """Nothing is saved. body: plan, name (when it is a saved one) -> what every step does and uses, and what is not right yet (plan.py: look)."""
    return plan.look(_plan(req["body"]), store.all_cards(app.base), str(req["body"].get("name") or ""))


def _plan(body: dict) -> list[dict]:
    """The page's rows, checked for their shape (they come from outside)."""
    def go(rows, depth=0):
        if not isinstance(rows, list) or depth > 4 or not all(isinstance(r, dict) for r in rows):
            raise ValueError("Nothing to check.")
        out = []
        for r in rows:
            key = next((k for k in ("loop", "each") if k in r), "")
            if key:
                most = r.get("max") if isinstance(r.get("max"), int) else 3
                out.append(dict({k: r[k] for k in ("until", "ask", "detour") if k in r}, **{key: go(r[key], depth + 1), "max": max(1, min(most, 10 if key == "loop" else 30))}))
            else:
                keep = r.get("keep")
                out.append({"use": str(r.get("use") or ""), "what": str(r.get("what") or ""), **({"keep": keep} if isinstance(keep, list) and keep and all(isinstance(k, dict) for k in keep) else {})})
        return out
    return go(body.get("plan"))


def _from_plan(app, body: dict) -> dict:
    cards = store.all_cards(app.base)
    said = {"name": body.get("name"), "about": body.get("about"), "words": body.get("words") if isinstance(body.get("words"), list) else []}
    return plan.card(_plan(body), said, cards, store.own(app.base).get(str(body.get("old") or "")))


def one(app, req):
    """One card, its old versions (newest first) and the fixes the app learned for it."""
    card = _card(app, req["query"].get("name"))
    learned = [{"way": key.split(":")[1], "tool": key.split(":", 2)[2], **value} for key, value in ways.learned(app.base).items() if key.split(":")[0] == card["name"]]
    cards = store.all_cards(app.base)
    old = [dict(v, steps=[plan.sentence(r, cards) for r in plan.fold(v["do"]["chain"], cards)] if "chain" in v["do"] else []) for v in store.versions(app.base, card["name"])]
    return {"card": describe.view(card, cards), "versions": old, "learned": learned, "plan": plan.fold(card["do"].get("chain") or [], cards)}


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
    """body: card (or plan, name, about, words, old: the workflow it was opened from), new (true = a piece of this name must not be there yet), replace (true = it may stand in for a built-in one)."""
    body = req["body"]
    if "plan" in body:
        rows, was = _plan(body), str(body.get("old") or "")
        bad = plan.look(rows, store.all_cards(app.base), str(body.get("name") or ""))["problems"] if rows else [{"path": "", "text": "Add at least one step."}]
        if bad:
            raise ValueError("Not saved yet:\n- " + "\n- ".join((f"Step {plan.number(p['path'])}: " if p["path"] else "") + p["text"] for p in bad))
        body = dict(body, card=_from_plan(app, body), old=was)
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


ROUTES = {("GET", "/api/pieces"): page, ("GET", "/api/pieces/card"): one, ("POST", "/api/pieces/check"): check, ("POST", "/api/pieces/plan"): look_plan, ("POST", "/api/pieces/save"): save,
          ("POST", "/api/pieces/back"): back, ("POST", "/api/pieces/remove"): remove, ("POST", "/api/pieces/copy"): copy, ("POST", "/api/pieces/dry"): dry,
          ("POST", "/api/pieces/run"): run, **api_lay.ROUTES}
