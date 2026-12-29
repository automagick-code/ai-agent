"""Puts the line of the model race in order (core/race_chance.py) and writes the reason beside each. Called after every look."""
from __future__ import annotations

import logging
import time

from core import race_chance, race_marks

log = logging.getLogger("web")
MOST_MINE, BREATH = 8, .3


def mine(app) -> dict[str, list[dict]]:
    """name -> benchmark numbers of his own models, by their makers."""
    from . import idle_tests, race_run
    his, out = set(race_run.his(app)), {}
    star = app.settings.load().get("starred", "")
    rows = [m for m in app.get_scan()["models"] if any(q["key"] in his for q in m["quants"]) and idle_tests.talks(m)]
    for m in sorted(rows, key=lambda m: not any(q["key"] == star for q in m["quants"]))[:MOST_MINE]:
        out[m["name"]] = race_marks.of(app.base, m["id"])["marks"] if m.get("source") == "hub" else []
        time.sleep(BREATH)
    return out


def order(app, rows: list[dict], usual: list[str]) -> dict[str, dict]:
    """repo -> {"place", "chance"}. usual: the order without numbers (his model's, or how much a model is talked about); it decides between equals."""
    his, out = mine(app), []
    for r in rows:
        try:
            points, why = race_chance.rate(r, race_marks.of(app.base, r["repo"], r.get("base") or r.get("made_of") or ""), his)
        except Exception as exc:                      # a page nobody foresaw must not stop the race
            log.warning("race, order: %s: %s", r["repo"], exc)
            points, why = 0.0, "Its page could not be read"
        out.append((points + 2 * (1 - (usual.index(r["repo"]) if r["repo"] in usual else len(usual)) / max(1, len(usual))), r["repo"], why))
        time.sleep(BREATH)
    return {repo: {"place": n, "chance": why} for n, (_p, repo, why) in enumerate(sorted(out, key=lambda x: -x[0]))}
