"""OUTSIDE MODELS AS ADVISERS (his wish, 12-26): which services there are, which role asks which model, and in which projects it may. Everything is off until he turns it on, on the page "Outside help".
They answer in text; the local model does the work. Keys: outside_keys.py, one request: outside_send.py, one after the other: outside_chain.py, what is taken out before sending: outside_clean.py.
Kept in config/outside.json. The model can not change it."""
from __future__ import annotations

import ipaddress
import re
import urllib.parse
from pathlib import Path

from . import outside_keys
from .store import JsonStore

FIXED = {"openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"), "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta"), "anthropic": ("Anthropic", "https://api.anthropic.com/v1")}
ROLES = {"helper": "Helper", "architect": "Architect"}
FLAGS = ("on", "auto", "files")                       # of a project: may ask; sends without asking him; lines of files may go along
ALL, NO_PROJECT, MOST_ROWS, MOST_OWN = "all", "none", 6, 5      # all: what counts for every project that has nothing of its own
NUMBERS = {"rounds": (3, 1, 6), "seconds": (180, 10, 900)}      # answers for one step; how long one service may take


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "outside.json")


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def load(base) -> dict:
    """Everything as it stands, also when the file is old or broken: what is not clearly on is off."""
    d = _store(base).load()
    on = _dict(d.get("on"))
    own = [{"id": str(s["id"]), "kind": "openai", "name": str(s.get("name") or s["id"]), "url": str(s["url"])} for s in d.get("own") or [] if isinstance(s, dict) and s.get("id") and s.get("url")] if isinstance(d.get("own"), list) else []
    from . import contacts
    people = [c for c in map(contacts.clean, d.get("contacts") if isinstance(d.get("contacts"), list) else []) if c]
    services = [{"id": k, "kind": k, "name": n, "url": u} for k, (n, u) in FIXED.items()] + own
    roles = {}
    for role in ROLES:
        r = _dict(_dict(d.get("roles")).get(role))
        rows = r.get("line") if isinstance(r.get("line"), list) else []
        roles[role] = {"on": role == "helper" or r.get("on") is True, "several": r.get("several") is True, "line": [{"service": str(x.get("service") or ""), "model": str(x.get("model") or ""), "paid": x.get("paid") is True} for x in rows if isinstance(x, dict)][:MOST_ROWS]}
    out = {"services": [dict(s, on=on.get(s["id"]) is True) for s in services], "roles": roles, "contacts": people,
           "projects": {str(k): {f: _dict(v).get(f) is True for f in FLAGS} for k, v in _dict(d.get("projects")).items()}}
    for key, (usual, low, high) in NUMBERS.items():
        out[key] = d[key] if type(d.get(key)) is int and low <= d[key] <= high else usual
    return out


def local(url: str) -> bool:
    """An address on this PC or in his own network."""
    host = urllib.parse.urlsplit(url).hostname or ""
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return host.lower() == "localhost"


def free(service: dict, model: str) -> bool:
    """Known to cost nothing. Everything else counts as paid."""
    return service["kind"] == "openrouter" and model.endswith(":free") or local(service["url"])


def why_not(base, now: dict, row: dict) -> str:
    """What keeps this row from being asked; "" = it can be."""
    if (c := next((c for c in now["contacts"] if c["id"] == row["service"]), None)):
        return ("" if c["way"] or c.get("flow") else "write down how it is asked") if c["kind"] == "way" else why_not(base, now, c)
    s = next((s for s in now["services"] if s["id"] == row["service"]), None)
    if not s:
        return "choose a service"
    if not s["on"]:
        return f"{s['name']} is switched off"
    if not outside_keys.there(base, s["id"]) and not local(s["url"]):
        return f"{s['name']} has no key"
    if not row["model"]:
        return "write the name of a model"
    return "" if row["paid"] or free(s, row["model"]) else "this model may cost money: tick that you want it"


def line(base, role: str) -> list[dict]:
    """The rows of this role that can be asked, in his order: {service, model}. Never one he did not write there himself."""
    now = load(base)
    if not now["roles"][role]["on"]:
        return []
    return [row(now, r) for r in now["roles"][role]["line"] if not why_not(base, now, r)]


def only(base, who: str) -> list[dict]:
    """One contact alone, in the form of line()."""
    now, r = load(base), {"service": who, "model": "", "paid": False}
    return [row(now, r)] if any(c["id"] == who for c in now["contacts"]) and not why_not(base, now, r) else []


def row(now: dict, r: dict) -> dict:
    """What is asked behind a row: {service, model}, for a contact (contacts.py) also contact and first, the text he wants in front."""
    c = next((c for c in now["contacts"] if c["id"] == r["service"]), None)
    if c and c["kind"] == "way":
        return {"service": {"id": c["id"], "kind": "way", "name": c["name"], "url": ""}, "model": "in the way you wrote down", "contact": c, "first": c["first"]}
    more = {"contact": c, "first": c["first"]} if c else {}
    r = c or r
    return {"service": next(s for s in now["services"] if s["id"] == r["service"]), "model": r["model"], **more}


def flags(base, projects) -> dict:
    """What he allowed for this chat. projects: its project and those it uses; the strictest one counts. A project without a setting of its own takes that of ALL."""
    kept = load(base)["projects"]
    rows = [kept.get(str(p), kept.get(ALL, {})) for p in (NO_PROJECT if p is None else p for p in projects or [None])]
    return {f: all(r.get(f) is True for r in rows) and all(r.get("on") is True for r in rows) for f in FLAGS}


# ---------- his changes ----------
def _address(text: str) -> str:
    url = re.sub(r"/chat/completions/?$", "", str(text or "").strip()).rstrip("/")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or re.search(r"\s", url):
        raise ValueError("Write the address like https://example.com/v1, without a key in it.")
    if parts.scheme == "http" and not local(url):
        raise ValueError("Only https:// is safe for a key. http:// is allowed for this PC and your own network.")
    return url


def model_name(text) -> str:
    model = str(text or "").strip()
    if not re.fullmatch(r"[\w.:/@~+-]{0,150}", model, re.A) or ".." in model:
        raise ValueError("That is no name of a model. Copy it from the page of the service, for example maker/model:free.")
    return model


def _rows(rows, services: set) -> list[dict]:
    out = []
    for x in rows if isinstance(rows, list) else []:
        model = model_name(_dict(x).get("model"))
        if _dict(x).get("service") in services:
            out.append({"service": x["service"], "model": model, "paid": x.get("paid") is True})
    return out[:MOST_ROWS]


def change(base, b: dict) -> None:
    """One click of his. Keys do not come this way."""
    store, now = _store(base), load(base)
    ids, op = {s["id"] for s in now["services"]}, b.get("op")
    if op == "service" and b.get("service") in ids:
        store.change(lambda d: {"on": {**_dict(d.get("on")), b["service"]: b.get("on") is True}})
    elif op == "add":
        url, name = _address(b.get("url")), " ".join(str(b.get("name") or "").split())[:40]
        own = [s for s in now["services"] if s["id"] not in FIXED]
        if len(own) >= MOST_OWN:
            raise ValueError(f"At most {MOST_OWN} addresses of your own.")
        id_ = next(f"own-{n}" for n in range(1, 99) if f"own-{n}" not in ids)
        outside_keys.remove(base, id_)                # a new address never gets the key of an old one
        store.change(lambda d: {"on": {**_dict(d.get("on")), id_: False}, "own": [*(d.get("own") or []), {"id": id_, "name": name or urllib.parse.urlsplit(url).hostname, "url": url}]})
    elif op == "drop" and b.get("service") in ids - set(FIXED):
        outside_keys.remove(base, b["service"])
        store.change(lambda d: {"own": [s for s in d.get("own") or [] if s.get("id") != b["service"]], "on": {k: v for k, v in _dict(d.get("on")).items() if k != b["service"]},
                                "roles": {k: {**_dict(r), "line": [x for x in _dict(r).get("line") or [] if x.get("service") != b["service"]]} for k, r in _dict(d.get("roles")).items()}})
    elif op == "role" and b.get("role") in ROLES:
        new = {**{k: b[k] is True for k in ("on", "several") if k in b}, **({"line": _rows(b["line"], ids | {c["id"] for c in now["contacts"]})} if "line" in b else {})}
        store.change(lambda d: {"roles": {**_dict(d.get("roles")), b["role"]: {**_dict(_dict(d.get("roles")).get(b["role"])), **new}}})
    elif op == "contact":
        from . import contacts
        store.change(lambda d: {"contacts": contacts.put(base, b.get("contact") or {})})
    elif op == "contact_drop":
        store.change(lambda d: {"contacts": [c for c in now["contacts"] if c["id"] != b.get("id")],
                                "roles": {k: {**_dict(r), "line": [x for x in _dict(r).get("line") or [] if x.get("service") != b.get("id")]} for k, r in _dict(d.get("roles")).items()}})
    elif op == "project" and b.get("flag") == "own" and re.fullmatch(r"\d{1,9}|none", str(b.get("project"))):      # nothing of its own any more
        store.change(lambda d: {"projects": {k: v for k, v in _dict(d.get("projects")).items() if k != str(b["project"])}})
    elif op == "project" and re.fullmatch(r"\d{1,9}|none|all", str(b.get("project"))) and b.get("flag") in FLAGS:
        key, on = str(b["project"]), b.get("on") is True
        new = {f: False for f in FLAGS} if b["flag"] == "on" and not on else {b["flag"]: on}      # off = all of it off: on again begins with asking
        store.change(lambda d: {"projects": {**_dict(d.get("projects")), key: {**(now["projects"].get(key) or now["projects"].get(ALL) or {}), **new}}})
    elif op == "number" and b.get("name") in NUMBERS:
        _usual, low, high = NUMBERS[b["name"]]
        if type(b.get("value")) is not int or not low <= b["value"] <= high:
            raise ValueError(f"A whole number from {low} to {high}.")
        store.change(lambda d: {b["name"]: b["value"]})
    else:
        raise ValueError("That can not be changed.")
