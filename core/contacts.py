"""CONTACTS (his wish, 12-26 15:21): a list he makes himself of whom the agent can ask, and how. A contact takes anything: a model with a key, or plain instructions ("open this website, paste the text there, bring the answer back") that the local model carries out.
Each one can be the helper or the architect (outside.py), or be asked by name with the tool ask_contact. Kept in config/outside.json; the model can not change it.
He sees the exact text before it goes out. His yes to it counts for pressing "send" on the contact's own website too, once, and only while that very text stands in the box there (browse_gate.py)."""
from __future__ import annotations

import re
import time

from . import flows, outside, outside_text, site_rules

MOST, LASTS = 30, 1800                                # contacts; seconds a yes to a text counts for sending it
SPEC = {"type": "function", "function": {"name": "ask_contact", "description": "", "parameters": {"type": "object", "required": ["name", "question"], "properties": {"name": {"type": "string"}, "question": {"type": "string", "description": "The whole question, understood alone: it knows nothing of this chat or this PC"}}}}}
WAY = """The user said yes. Ask the contact "{name}" now, in the way the user wrote it down:
{way}
THE TEXT TO GIVE IT, exactly and whole, nothing before or behind it:
<<<
{text}
>>>
Websites go through the tool browser. Wait until the whole answer is there (op read again), then use it for what you are doing. {outside}"""
SENDS = {"this sends or posts something", "this sends or keeps what was typed on this page", "the app can not read what this button does"}
_yes: dict[str, dict] = {}                            # chat -> {site, text, until}


def clean(d) -> dict | None:
    if not isinstance(d, dict) or not re.fullmatch(r"contact-\d+", str(d.get("id"))) or not str(d.get("name") or "").strip():
        return None
    text = lambda k, most: str(d.get(k) or "").strip()[:most]      # noqa: E731
    return {"id": d["id"], "name": " ".join(text("name", 40).split()), "kind": "way" if d.get("kind") == "way" else "key", "about": " ".join(text("about", 200).split()), "first": text("first", 4000),
            "service": text("service", 40), "model": text("model", 150), "paid": d.get("paid") is True, "way": text("way", 20000), "flow": text("flow", 80), "site": text("site", 200)}


def put(base, b: dict) -> list[dict]:
    """The list with this one in it, new or changed. Raises ValueError in his words."""
    now = outside.load(base)
    rows = now["contacts"]
    old = next((c for c in rows if c["id"] == b.get("id")), None)
    id_ = old["id"] if old else f"contact-{max([int(c['id'][8:]) for c in rows], default=0) + 1}"
    new = clean({**(old or {}), **{k: v for k, v in b.items() if k != "id"}, "id": id_})
    if not new:
        raise ValueError("Give it a name.")
    if any(c["name"].lower() == new["name"].lower() and c["id"] != id_ for c in rows):
        raise ValueError("There is a contact with this name already.")
    if new["site"]:
        new["site"] = site_rules.entry(site_rules.typed(new["site"]))
    if new["kind"] == "key":
        new["model"] = outside.model_name(new["model"])
        if new["service"] and new["service"] not in {s["id"] for s in now["services"]}:
            raise ValueError("Choose a service.")
    if not old and len(rows) >= MOST:
        raise ValueError(f"At most {MOST} contacts.")
    return [new if c["id"] == id_ else c for c in rows] if old else [*rows, new]


def ready(base) -> list[dict]:
    """Those that can be asked now."""
    now = outside.load(base)
    return [c for c in now["contacts"] if not outside.why_not(base, now, {"service": c["id"], "model": "", "paid": False})]


def find(base, name: str) -> dict:
    rows, name = ready(base), " ".join(str(name or "").lower().split())
    hits = [c for c in rows if c["name"].lower() == name] or [c for c in rows if name and (name in c["name"].lower() or c["name"].lower() in name)]
    if len(hits) != 1:
        raise ValueError("There is no such contact. " + (f"The user has: {', '.join(c['name'] for c in rows)}." if rows else "The user makes them under Security, Connections."))
    return hits[0]


def several(base, names) -> list[dict]:
    """"A and B", "A, B" or "all": more than one is asked at the same time (outside_chain.several). Those with instructions the local model can only ask one after the other."""
    said = " ".join(str(names or "").split())
    rows = [c for c in ready(base) if c["kind"] == "key"]
    if re.fullmatch(r"(?:all|everybody|everyone|all of them)", said, re.I) and rows:
        return rows[:4]
    try:
        return [find(base, said)]
    except ValueError:
        parts = [p for p in re.split(r"\s*(?:,|&|\band\b)\s*", said) if p]
        if len(parts) < 2:
            raise
    out = list({c["id"]: c for c in (find(base, p) for p in parts)}.values())
    if len(out) > 1 and any(c["kind"] == "way" for c in out):
        raise ValueError("Ask those one after the other: " + ", ".join(c["name"] for c in out if c["kind"] == "way") + " is asked in the way the user wrote down.")
    return out[:4]


def specs(base) -> list[dict]:
    """The tool, only when there is somebody to ask."""
    rows = ready(base)
    if not rows:
        return []
    told = "; ".join(c["name"] + (f" ({c['about']})" if c["about"] else "") for c in rows)
    return [{**SPEC, "function": {**SPEC["function"], "description": f"Ask one of the user's contacts, when he says so or when the job needs what only it can do. The user sees the text first. name can be several (\"A and B\") or \"all\": they are asked at once, then compare their answers and say where they differ. They are: {told}."}}]


def way(chat: str, base, contact: dict, text: str) -> str:
    """After his yes: what the local model has to do. The yes is kept for the press of "send"."""
    if contact["site"]:
        site_rules.allow(base, chat, contact["site"])
        _yes[chat] = {"site": contact["site"], "text": _flat(text), "until": time.time() + LASTS}
    return WAY.format(name=contact["name"], way=(contact["way"] + flows.under(base, contact["way"]).replace("He means", " This means") + ("\n" + flows.text(base, contact["flow"]) if contact["flow"] else "")).strip(), text=text, outside=outside_text.OUTSIDE.format(who=contact["name"]))


def _flat(text: str) -> str:
    return re.sub(r"\s+", "", str(text))[:1200]


def sends(chat: str, host: str, d: dict, reasons: list[str]) -> bool:
    """Is this the press that sends the very text he said yes to, on that contact's website? Counts once."""
    yes = _yes.get(chat)
    if not yes or time.time() > yes["until"] or not reasons or not set(reasons) <= SENDS or not site_rules.fits(host, [yes["site"]]) or d.get("secrets") or d.get("card"):
        return False
    filled = [_flat(v) for _n, v in d.get("fields") or [] if v and v not in ("ticked", "not ticked")]
    return any(v.startswith(yes["text"]) for v in filled) and sum(map(bool, filled)) == 1


def sent(chat: str) -> None:
    _yes.pop(chat, None)
