"""EACH CONNECTION BY ITSELF (his wish, 12-27): what may be allowed from there, its times and its behavior are kept with the connection (config/reach.json, ways[ID]["own"]). What he has not changed there counts as it stood for all of them until now (settings.json, phone.*), so nothing of his is lost and nothing gets looser.
A connection that was removed stays behind as a bare mark: a job that was set from there may then do nothing that needs his yes, and its number is never given to another one."""
from __future__ import annotations

import re

from .. import options, outside_keys, policy
from . import MARK, kept, way

GROUPS = ("phone_may", "phone")
MAY = [s["id"] for g, _t, items in options.GROUPS if g == "phone_may" for s in items if s["id"].startswith("phone.may.")]
HARD = ("phone.may.money", "phone.may.secrets", "phone.may.security", "phone.may.final")      # may.NEVER
START = {"careful": ("Careful", "As it comes: small things are asked on the phone, the rest waits at the PC.", {**{i: options.default(i) for i in MAY}, "phone.only_talk": False, "phone.files_out": "ask"}),
         "talk": ("Only messages", "It answers, reads and looks things up. It changes nothing, runs nothing and asks nothing there.", {**{i: "no" for i in MAY}, "phone.only_talk": True, "phone.files_out": "no"}),
         "all": ("Everything I may do at the PC", "Also money, passwords, Windows itself and deleting without a copy. What asks you at the PC asks you there.", {**{i: "yes" if i in HARD else "ask" for i in MAY}, "phone.only_talk": False, "phone.files_out": "ask"})}
MOST = 8


def listed(base, ways: dict) -> dict:
    """Those that stand in his list: set up or added by him, now or before there was a list."""
    return {i: cls for i, cls in ways.items() if kept.conf(base, i) or any(f.get("secret") and kept.there(base, i, f["id"]) for f in cls.fields)}


def every(base) -> dict:
    """id -> class: the kinds there are, and the further ones he added. Not the removed ones."""
    kinds, rows = way.every(), kept.config(base).load()["ways"]
    more = {i: kinds[r["kind"]] for i, r in rows.items() if isinstance(r, dict) and r.get("kind") in kinds}
    return {i: c for i, c in {**kinds, **more}.items() if not kept.conf(base, i).get("gone")}


def name(base, id_: str, cls) -> str:
    return str(kept.conf(base, id_).get("name") or "") or cls.title


def named(base, id_: str, text) -> None:
    text = " ".join(str(text or "").split())[:40]
    if not text:
        raise ValueError("Give it a name.")
    if any(name(base, i, c).lower() == text.lower() for i, c in listed(base, every(base)).items() if i != id_):
        raise ValueError("There is a connection with this name already.")
    kept.configure(base, id_, name=text)


def add(base, kind: str) -> str:
    kinds, there = way.every(), listed(base, every(base))
    if kind not in kinds:
        raise ValueError("There is no such kind.")
    if len(there) >= MOST:
        raise ValueError(f"At most {MOST} connections.")
    rows = kept.config(base).load()["ways"]
    id_ = kind if kind not in there and kind not in rows else next(f"{kind}-{n}" for n in range(2, 999) if f"{kind}-{n}" not in rows)
    taken = {name(base, i, c) for i, c in there.items()}
    kept.configure(base, id_, kind=kind, on=False, name=next(t for t in (kinds[kind].title, *(f"{kinds[kind].title} {n}" for n in range(2, 99))) if t not in taken))
    return id_


def remove(base, id_: str, cls) -> None:
    for f in cls.fields:
        if f.get("secret"):
            outside_keys.remove(base, f"phone.{id_}.{f['id']}")
    kept.config(base).change(lambda d: {"ways": {**d["ways"], id_: {"gone": True}}, "first": "" if d["first"] == id_ else d["first"]})
    kept.state(base).change(lambda d: {"ways": {k: v for k, v in d["ways"].items() if k != id_}, "outbox": [r for r in d["outbox"] if r["to"] != id_]})


# ---------- what counts for one of them ----------
def way_of(chat: str) -> str:
    """phone-telegram-2-17900 -> telegram-2; "" for any other chat."""
    m = re.fullmatch(re.escape(MARK) + r"(.+)-\d+", str(chat or ""))
    return m[1] if m else ""


def there(base, id_: str) -> bool:
    return id_ in every(base)


def put(base, id_: str, values: dict) -> None:
    """Clicks of his on this one connection."""
    known = {s["id"] for g, _t, items in options.GROUPS if g in GROUPS for s in items}
    if not set(values) <= known:
        raise ValueError("There is no such setting.")
    new = {k: options.clean(k, v) for k, v in values.items()}
    kept.config(base).change(lambda d: {"ways": {**d["ways"], id_: {**(d["ways"].get(id_) or {}), "own": {**((d["ways"].get(id_) or {}).get("own") or {}), **new}}}})


def start(base, id_: str, which: str) -> None:
    if which not in START:
        raise ValueError("There is no such set.")
    put(base, id_, START[which][2])


def view(base, id_: str, kind: str) -> dict:
    opt = kept.opt(base, id_)
    groups = [{"id": g, "title": title, "items": [dict(s, value=opt(s["id"])) for s in items if not s.get("old") and (s["id"] != "phone.minutes" or kind in ("mail", "flow"))]} for g, title, items in options.GROUPS if g in GROUPS]
    return {"groups": groups, "start": "talk" if opt("phone.only_talk") is True else next((k for k, (_t, _h, v) in START.items() if all(opt(i) == x for i, x in v.items())), "")}


def gate_talk(opt, name_: str) -> None:
    """The set "Only messages": reading and answering, nothing else, whatever the page Permissions says."""
    if opt("phone.only_talk") is True and name_ not in ("read_file", "list_folder", "search_files", "find_files", "search_chats", "picture", "web_search", "web_fetch", "phone", "note"):
        raise policy.NotRun("The user has set that messages from there are only answered: nothing is changed, run or started from outside. Say what you would do, and that he can do it at the PC. Do not try another way.")
