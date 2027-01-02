"""THE NAME "NATURAL" (his word 01-02 01:09): the third way with mouse and keyboard, and the second way of typing, are called natural in the code and in the saved files too. What older versions saved under two other names is changed once at the start, before anything reads it."""
from __future__ import annotations

from pathlib import Path

from .store import JsonStore

OLD = ("hu" + "man", "per" + "son")                   # the names of before; they stand nowhere else
FILES = ("manner", "site_ways", "ways_learned", "ways")
KEYS = {"way", "type", "path"}


def _new(x, key: str = ""):
    if isinstance(x, dict):
        return {k: _new(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [_new(v, key) for v in x]
    return "natural" if x in OLD and key in KEYS else x


def convert(base, settings=None) -> int:
    """How many files had old names."""
    n = 0
    for name in FILES:
        file = Path(base) / "config" / f"{name}.json"
        if file.is_file():
            store = JsonStore(file)
            now = store.load()
            if (new := _new(now)) != now:
                store.save(new)
                n += 1
    if settings is not None:
        agent = dict(settings.load().get("agent") or {})
        if hit := {k: "natural" for k in ("input.way", "input.type") if agent.get(k) in OLD}:
            settings.update(agent={**agent, **hit})
            n += 1
    return n
