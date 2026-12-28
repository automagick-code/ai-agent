"""THE MODEL RACE (his wish 12-27 23:14 and 23:17): one new model at a time is fetched, gets the same tests as his own, and goes again when it is better at nothing. What is better stays, with a report on what it is better at.
The list: config/model_race.json. The tests and their results: core/model_roles.py, the same table as always. Only what the race itself fetched is ever removed."""
from __future__ import annotations

import time
from pathlib import Path

from . import model_roles
from .store import JsonStore

STATES = ("found", "getting", "testing", "kept", "gone", "failed", "skipped")
EARLY, FAR = 6, .2                                    # after so many tests a model that is so far behind has lost
FASTER = 1.1
MOST = 60


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "model_race.json", {"rows": [], "looked": 0, "said": ""})


def rows(base) -> list[dict]:
    return store(base).load()["rows"]


def put(base, repo: str, **more) -> None:
    """Changes one line, or makes it."""
    def do(d: dict) -> dict:
        old = next((r for r in d["rows"] if r["repo"].lower() == repo.lower()), None)
        new = {**(old or {"repo": repo, "state": "found", "at": time.time()}), **more}
        out = [new if r is old else r for r in d["rows"]] if old else [*d["rows"], new]
        done = [r for r in out if r["state"] in ("gone", "failed", "skipped")]
        return {"rows": [r for r in out if r not in done[:max(0, len(out) - MOST)]]}
    store(base).change(do)


def drop(base, repo: str) -> None:
    store(base).change(lambda d: {"rows": [r for r in d["rows"] if r["repo"].lower() != repo.lower()]})


def now(base) -> dict | None:
    """The one that is under way."""
    return next((r for r in rows(base) if r["state"] in ("getting", "testing")), None)


def following(base) -> dict | None:
    """The next one: first those he named, then in the order of the list."""
    left = [r for r in rows(base) if r["state"] == "found" and r.get("quant")]
    return min(left, key=lambda r: (not r.get("his"), r.get("place", 99), r["at"])) if left else None


# ---------- who won ----------
def _score(did: dict) -> float:
    return sum(x["right"] for x in did.values()) / len(did)


def compare(base, new: str, his: list[str], speeds: dict[str, float], only: str = "") -> dict:
    """new against the best of his models, kind of work by kind of work. only: the one kind a slow model was fetched for.
    {"better": [...], "worse": [...], "same": [...], "faster": times or 0, "keep": bool, "left": kinds without enough tests}"""
    all_ = model_roles.results()
    out = {"better": [], "worse": [], "same": [], "left": [], "faster": 0.0, "keep": False}
    mine, theirs, tests = 0.0, 0.0, 0
    for role in model_roles.roles(base):
        if only and role["id"] != only:
            continue
        a = model_roles._of(all_, new, role["tests"])
        others = [(m, d) for m in his if (d := model_roles._of(all_, m, role["tests"]))]
        both = [(m, d, [t for t in a if t in d]) for m, d in others]
        both = [x for x in both if x[2] and len(x[2]) * 2 >= len(role["tests"])]
        if not both:
            out["left"].append(role["name"])
            continue
        best = both[0]
        for x in both[1:]:
            if model_roles.better(role, x[1], best[1]) > 0:
                best = x
        m, d, same = best
        got, was = _score({t: a[t] for t in same}), _score({t: d[t] for t in same})
        line = {"role": role["name"], "right": round(100 * got), "was": round(100 * was), "than": m, "minutes": round(sum(a[t]["minutes"] for t in same)), "minutes_was": round(sum(d[t]["minutes"] for t in same)), "tests": len(same)}
        how = model_roles.better(role, a, d)
        out["better" if how > 0 else "worse" if how < 0 else "same"].append(line)
        mine, theirs, tests = mine + got * len(same), theirs + was * len(same), tests + len(same)
    top = max((speeds.get(m) or 0 for m in his), default=0)
    if speeds.get(new) and top:
        out["faster"] = round(speeds[new] / top, 2)
    near = tests and mine / tests >= theirs / tests - 2 * model_roles.CLOSE
    out["keep"] = bool(out["better"]) or bool(near and out["faster"] >= FASTER)      # a tiny one is always quick: quick alone counts only when it is about as clever
    return out


def lost_already(base, new: str, his: list[str]) -> str:
    """After a few tests: is it so far behind that the rest is wasted? "" = go on."""
    all_, tests = model_roles.results(), [t for r in model_roles.roles(base) for t in r["tests"]]
    a = model_roles._of(all_, new, tests)
    if len(a) < EARLY:
        return ""
    gaps = [(_score({t: d[t] for t in same}) - _score({t: a[t] for t in same}), len(same)) for m in his if len(same := [t for t in a if t in (d := model_roles._of(all_, m, tests))]) >= EARLY]
    return f"far behind after {len(a)} tests" if gaps and max(gaps)[0] >= FAR else ""


def words(c: dict, label) -> str:
    """The report in plain words. label(key) -> name."""
    def line(x: dict) -> str:
        return f"{x['role']}: {x['right']} % right instead of {x['was']} %, {x['minutes']} minutes instead of {x['minutes_was']} ({x['tests']} tests, against {label(x['than'])})"
    out = []
    if c["better"]:
        out.append("Better at " + "; ".join(map(line, c["better"])) + ".")
    if c["faster"]:
        out.append(f"Writes {c['faster']:g} times as fast as your fastest." if c["faster"] >= 1 else f"Slower: {c['faster']:g} times the speed of your fastest.")
    if c["worse"]:
        out.append("Worse at " + "; ".join(map(line, c["worse"])) + ".")
    if c["same"]:
        out.append("About the same at " + ", ".join(x["role"] for x in c["same"]) + ".")
    if c["left"]:
        out.append("Not enough tests for " + ", ".join(c["left"]) + ".")
    return " ".join(out)
