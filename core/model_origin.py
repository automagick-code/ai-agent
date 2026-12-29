"""WHO FETCHED A MODEL: he or the model race. HARD RULE (his word 12-28 20:08): the app itself never deletes a model he downloaded. Only what the race fetched may go by itself, and when nobody knows who fetched it, it is his.
Kept in config/model_origin.json. The one place that asks before the app deletes something: web/model_away.py by_app()."""
from __future__ import annotations

import time
from pathlib import Path

from . import race
from .store import JsonStore


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "model_origin.json", {"race": {}, "his": []})


def repo_of(key: str) -> str:
    return key.split("::")[0].lower()


def fetched(base, key: str) -> None:
    """The race has brought this one."""
    store(base).change(lambda d: {"race": {**d["race"], key: time.time()}})


def his(base, repo: str) -> None:
    """He downloaded something of this model himself, or says "keep it": from now on the whole of it is his, whatever the race did with it before."""
    store(base).change(lambda d: {"his": sorted({*d["his"], repo_of(repo)})})


def forget(base, key: str) -> None:
    """It was deleted."""
    store(base).change(lambda d: {"race": {k: v for k, v in d["race"].items() if k != key}})


def by_race(base, key: str) -> bool:
    d = store(base).load()
    if repo_of(key) in d["his"]:
        return False
    if key in d["race"]:
        return True
    row = next((r for r in race.rows(base) if r.get("key") == key), None)      # models of the time before this file: the race wrote down what was here before it began
    return bool(row and isinstance(row.get("before"), list) and key not in row["before"])


def may_go(base, model: dict) -> str:
    """"" = the app may delete the whole model by itself, else why not. model: one of the scan, with every size of it."""
    if not model.get("quants"):
        return "Nobody knows what it is, so nothing was removed."
    if all(by_race(base, q["key"]) for q in model["quants"]):
        return ""
    return "Another size of it was yours before, so nothing was removed." if any(by_race(base, q["key"]) for q in model["quants"]) else "It was yours before, so nothing was removed."
