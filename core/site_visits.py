"""WHERE THE MODEL WAS IN HIS BROWSER, and what it did there (his word 12-28 20:08: "if it goes someplace, it should add an entry ... and tell me the last time it was there ... did it click on something?"). config/site_visits.json, on this PC only.
What it typed is only noted for a search; into other boxes "wrote into" and the name of the box. Never a password."""
from __future__ import annotations

import time
from pathlib import Path

from . import site_rules
from .store import JsonStore

SITES, DID = 300, 40                                  # so many websites are kept, and so many steps for each; the oldest go first


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_visits.json")


def load(base) -> dict:
    return {k: v for k, v in _store(base).load().items() if isinstance(v, dict) and v.get("at")}


def note(base, host: str, did: str) -> None:
    name = site_rules.whole(site_rules.entry(host))

    def change(d: dict) -> dict:
        old = d.get(name) or {}
        now = {name: {"at": time.time(), "first": old.get("first") or time.time(), "times": old.get("times", 0) + did.startswith("opened"), "did": [*old.get("did", []), [time.time(), " ".join(did.split())[:200]]][-DID:]}}
        rows = sorted((k for k, v in d.items() if k != name and isinstance(v, dict) and v.get("at")), key=lambda k: d[k]["at"])
        return {**now, **{k: {} for k in rows[:max(0, len(rows) + 1 - SITES)]}}
    _store(base).change(change)


def drop(base, name: str) -> None:
    _store(base).change(lambda d: {name: {}})
