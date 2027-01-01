"""WHERE THE MODEL WAS IN HIS BROWSER, and what it did there (his word 12-28 20:08: "if it goes someplace, it should add an entry ... and tell me the last time it was there ... did it click on something?"). config/site_visits.json, on this PC only.
What it typed is only noted for a search; into other boxes "wrote into" and the name of the box. Never a password."""
from __future__ import annotations

import time
from pathlib import Path

from . import site_rules
from .store import JsonStore

PARTS = 30                                            # of one website
SITES, DID = 300, 40                                  # so many websites are kept, and so many steps for each; the oldest go first


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_visits.json")


def load(base) -> dict:
    return {k: v for k, v in _store(base).load().items() if isinstance(v, dict) and v.get("at")}


def note(base, host: str, did: str) -> None:
    own = site_rules.entry(str(host))
    name = site_rules.whole(own)

    def change(d: dict) -> dict:
        old = d.get(name) or {}
        now = {name: {"at": time.time(), "first": old.get("first") or time.time(), "times": old.get("times", 0) + did.startswith("opened"), "did": [*old.get("did", []), [time.time(), " ".join(did.split())[:200]]][-DID:], "parts": _with(old, own, did) if own != name else old.get("parts") or {}}}
        rows = sorted((k for k, v in d.items() if k != name and isinstance(v, dict) and v.get("at")), key=lambda k: d[k]["at"])
        return {**now, **{k: {} for k in rows[:max(0, len(rows) + 1 - SITES)]}}
    _store(base).change(change)


def _with(old: dict, part: str, did: str) -> dict:
    """search.ebay.com below ebay.com: when it was there last, and how often."""
    rows = dict(old.get("parts") or {})
    was = rows.pop(part, None) or {}
    return dict([*rows.items(), (part, {"at": time.time(), "times": was.get("times", 0) + did.startswith("opened")})][-PARTS:])


def part(base, place: str, on: bool = True) -> None:
    """He puts a part of a website into the list, or takes it off."""
    name = site_rules.main(place)

    def change(d: dict) -> dict:
        old = d.get(name) or {"at": 1, "times": 0, "did": []}
        rows = {k: v for k, v in (old.get("parts") or {}).items() if k != place}
        return {name: {**old, "parts": {**rows, place: {"at": 0, "times": 0}} if on else rows}}
    _store(base).change(change)


def drop(base, name: str) -> None:
    _store(base).change(lambda d: {name: {}})
