"""ROLES IN ONE PLACE (his word 12-27 12:44 and 13:10): what a role is told, and when it counts. config/role_cards.json. The page: Chat, Roles (static/js/roles.js, web/api_roles.py).
- The app's own kinds of work (coding, writing, data, planning, talking): his words for them go along whenever that kind is done.
- Roles of his own: a prompt, a job flow, perhaps a contact that is asked; used always, for a kind of work, when he says the name, or when one of his words appears.
- The Helper is a role that is always there; the tools and steps point to it. What it does stands in CASES: one line for each way of getting stuck, and lines of his own for single tools or errors, which count first.
The prompt of the main role stands in core/roles.py, the model for a kind of work in core/switcher.py, its flow in core/flows.py."""
from __future__ import annotations

import re
from pathlib import Path

from .store import JsonStore

KINDS = {"coding": ("coding",), "writing": ("write",), "data": ("run", "look")}      # a role -> the planner's kinds of steps
TOLD = (*KINDS, "planning", "talking")                # kinds that may have words of his
CASES = {"step": ("A step does not work", "After everything the app tried itself, and before the step is given up.", "Give that step up, go on with the rest, and tell me"),
         "tool": ("A tool keeps failing", "The same tool failed several times in a row, or gives the same answer again and again.", "Stop, and tell me what is wrong"),
         "asks": ("Your model asks for help", "It says by itself that it is stuck.", "Write a text that I can hand to somebody")}
DO = ("outside", "flow", "usual")                     # ask an outside model or a contact; follow a job flow; what the app does without help (the third text above)
TRIES = (3, 2, 10)                                    # so often a tool may fail before the case "tool" counts
CHANGES = (*KINDS, "talking")                         # kinds whose own text he can change (role_texts.py); the planner's has a form the app reads back
MOST, LONG = 200, 50_000


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "role_cards.json")


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _text(x, most: int = LONG) -> str:
    return str(x or "").strip()[:most]


def _role(r) -> dict | None:
    r = _dict(r)
    name = " ".join(str(r.get("name") or "").split())[:40]
    if not name or not re.fullmatch(r"own-\d{1,4}", str(r.get("id"))):
        return None
    return {"id": r["id"], "name": name, "on": r.get("on") is not False, "prompt": _text(r.get("prompt")), "flow": _text(r.get("flow"), 200), "contact": _text(r.get("contact"), 80),
            "always": r.get("always") is True, "named": r.get("named") is not False, "words": _text(r.get("words"), 600), "kinds": [k for k in KINDS if k in (r.get("kinds") if isinstance(r.get("kinds"), list) else [])]}


def _case(c, own: bool = False) -> dict:
    c = _dict(c)
    out = {"do": c["do"] if c.get("do") in DO else "outside", "who": _text(c.get("who"), 80), "flow": _text(c.get("flow"), 200), "also": _text(c.get("also"), 200), "ask": _text(c.get("ask")), "then": _text(c.get("then"))}
    return {**out, "when": _text(c.get("when"), 300)} if own else out


def load(base) -> dict:
    """{told: {kind: text}, off: [kinds], own: [roles], instead: the role whose text stands in place of Main's ("" = Main), texts: {kind: his text for the app's own}, help: {case: _case}, help_own: [{when, ...}], tries}
    A case: do, who, flow (in place of asking), also (a flow beside the answer), ask (what is sent), then (what is done with the answer); "" = the usual."""
    d = store(base).load()
    tries, own = d.get("tries"), [r for r in map(_role, d.get("own") if isinstance(d.get("own"), list) else []) if r][:MOST]
    return {"instead": d["instead"] if d.get("instead") in ("plain", "compressor", *(r["id"] for r in own if r["on"])) else "", "texts": {k: _text(v) for k, v in _dict(d.get("texts")).items() if k in CHANGES and _text(v)},
            "told": {k: _text(v) for k, v in _dict(d.get("told")).items() if k in TOLD and _text(v)}, "off": [k for k in d.get("off") or [] if k in TOLD] if isinstance(d.get("off"), list) else [],
            "own": own, "help": {k: _case(_dict(d.get("help")).get(k)) for k in CASES},
            "help_own": [c for c in (_case(x, True) for x in (d.get("help_own") if isinstance(d.get("help_own"), list) else [])) if c["when"]][:MOST], "tries": tries if type(tries) is int and TRIES[1] <= tries <= TRIES[2] else TRIES[0]}


def keep_text(base, id_: str, text: str) -> None:
    store(base).change(lambda d: {"texts": {k: v for k, v in {**load(base)["texts"], id_: text}.items() if v}})


def change(base, b: dict) -> None:
    """One click of his."""
    now, op, file = load(base), b.get("op"), store(base)
    if op == "told" and b.get("id") in TOLD:
        file.change(lambda d: {"told": {**now["told"], b["id"]: _text(b.get("text"))}})
    elif op == "on" and b.get("id") in TOLD:
        file.change(lambda d: {"off": [k for k in now["off"] if k != b["id"]] + ([] if b.get("on") is True else [b["id"]])})
    elif op == "own":
        given = _dict(b.get("role"))
        ids = {r["id"] for r in now["own"]}
        id_ = given.get("id") if given.get("id") in ids else next(f"own-{n}" for n in range(1, 9999) if f"own-{n}" not in ids)
        role = _role({**given, "id": id_})
        if not role:
            raise ValueError("Give the role a name.")
        if any(r["name"].lower() == role["name"].lower() and r["id"] != id_ for r in now["own"]):
            raise ValueError("There is a role with this name.")
        file.change(lambda d: {"own": [role if r["id"] == id_ else r for r in now["own"]] + ([] if id_ in ids else [role])})
    elif op == "instead" and b.get("id") in ("", "plain", "compressor", *(r["id"] for r in now["own"])):
        file.change(lambda d: {"instead": b["id"], "own": [{**r, "on": r["on"] or r["id"] == b["id"]} for r in now["own"]]})
    elif op == "own_drop":
        file.change(lambda d: {"own": [r for r in now["own"] if r["id"] != b.get("id")]})
    elif op == "help" and b.get("case") in CASES:
        file.change(lambda d: {"help": {**now["help"], b["case"]: _case({**now["help"][b["case"]], **_dict(b.get("put"))})}})
    elif op == "help_own" and isinstance(b.get("rows"), list):
        file.change(lambda d: {"help_own": [_case(x, True) for x in b["rows"]][:MOST]})
    elif op == "tries" and type(b.get("value")) is int and TRIES[1] <= b["value"] <= TRIES[2]:
        file.change(lambda d: {"tries": b["value"]})
    else:
        raise ValueError("That can not be changed.")


# ---------- what the model is told ----------
def full(base, r: dict, project=None) -> str:
    """All that a role of his own says."""
    from . import flows, outside
    c = next((c for c in outside.load(base)["contacts"] if c["id"] == r["contact"]), None) if r["contact"] else None
    return "\n".join(filter(None, (r["prompt"], flows.text(base, r["flow"]) if r["flow"] else "", f"Ask the contact \"{c['name']}\" about it with the tool ask_contact, and work with the answer." if c else "", extras(base, r["id"], project))))


def extras(base, role: str, project=None) -> str:
    """What stands elsewhere and is meant for this role alone: notes (notes.py) and words for a tool (tool_words.py)."""
    from . import notes, tool_words
    return "\n".join(filter(None, (notes.for_role(base, role, project), tool_words.for_role(base, role))))


def told(base, kind: str, project=None) -> str:
    """His words for one of the app's own kinds, with the notes for it; "" = none, or switched off."""
    now = load(base)
    return "" if kind in now["off"] else "\n".join(filter(None, (now["told"].get(kind, ""), extras(base, kind, project))))


def on(base, kind: str) -> bool:
    return kind not in load(base)["off"]


def for_step(base, card: str, project=None) -> str:
    """For a step of this kind (core/flows.py for_kind): the words of the kind, and the roles of his own that count for it."""
    now = load(base)
    return "\n".join(filter(None, [told(base, k, project) for k, cards in KINDS.items() if card in cards] + [full(base, r, project) for r in now["own"] if r["on"] and r["id"] != now["instead"] and any(card in KINDS[k] for k in r["kinds"])]))


def _called(r: dict, message: str) -> bool:
    name = re.escape(r["name"])
    if r["always"]:
        return True
    if r["named"] and re.search(rf"\b(?:as|be|ask|use|take|play|role|with)\s+(?:the |a |an |my |your )?(?:role )?[\"']?{name}\b|\b{name} role\b|^\s*{name}\s*[:,]", message, re.I):
        return True
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", message, re.I) for w in map(str.strip, re.split(r"[,\n]", r["words"])) if len(w) > 1)


def under(base, message: str, project=None) -> str:
    """Goes below his message: the roles of his own that count for it. The one at the start of the chat stands there already."""
    now = load(base)
    hits = [r for r in now["own"] if r["on"] and r["id"] != now["instead"] and _called(r, str(message))]
    return "".join(f"\n\n(The user's role \"{r['name']}\" counts for this:\n{text})" for r in hits if (text := full(base, r, project)))


# ---------- the Helper ----------
def helps(base, case: str, happened: str) -> dict:
    """What is to be done now: {do, who, flow}. A line of his own whose words stand in what happened counts first."""
    now, low = load(base), str(happened).lower()
    for c in now["help_own"]:
        if any(w in low for w in (x.strip().lower() for x in re.split(r"[,\n]", c["when"])) if len(w) > 1):
            return c
    return now["help"].get(case) or _case({})
