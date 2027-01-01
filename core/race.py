"""THE MODEL RACE (his wish 12-27 23:14 and 23:17): one new model at a time is fetched, gets the same tests as his own, and goes again when it is better at nothing. What is better stays, with a report on what it is better at.
The list: config/model_race.json. The tests and their results: core/model_roles.py, the same table as always. Only what the race itself fetched is ever removed."""
from __future__ import annotations

import time
from pathlib import Path

from . import hf, model_roles, race_pick
from .short.bank import TEXT
from .store import JsonStore

STATES = ("found", "getting", "testing", "kept", "gone", "failed", "skipped")
EARLY, FAR = 6, .2                                    # after so many tests a model that is so far behind has lost
FASTER = 1.1
MOST = 60


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "model_race.json", {"rows": [], "looked": 0, "said": "", "had": {}})


def rows(base) -> list[dict]:
    return store(base).load()["rows"]


def put(base, repo: str, **more) -> None:
    """Changes one line, or makes it."""
    def do(d: dict) -> dict:
        old = next((r for r in d["rows"] if r["repo"].lower() == repo.lower()), None)
        new = {**(old or {"repo": repo, "state": "found", "at": time.time()}), **more}
        out = [new if r is old else r for r in d["rows"]] if old else [*d["rows"], new]
        done = [r for r in out if r["state"] in ("gone", "failed", "skipped")]
        kept = {**(d.get("had") or {}), **{n: {"repo": r["repo"], "state": r["state"], "at": r.get("ended") or time.time()} for r in out if _over(r) for n in names(r)}}
        return {"rows": [r for r in out if r not in done[:max(0, len(out) - MOST)]], "had": kept}
    store(base).change(do)


def names(r: dict) -> set[str]:
    """The model, whoever packed it: its own name and that of the one it was packed from."""
    return {race_pick.family(x) for x in (r["repo"], r.get("made_of") or "") if x}


def had(base) -> set[str]:
    """Models that are never fetched again by themselves: tested, failed, or not wanted (his word 12-28 18:46: "it needs to be able to remember that you already tested that model"). Kept for good, apart from the list, which only holds the newest.
    What he names himself, or "Forget", brings one back."""
    d = store(base).load()
    return set(d.get("had") or {}) | {n for r in d["rows"] if _over(r) for n in names(r)}


def unreached(r: dict) -> bool:
    """It was never tried: only Hugging Face could not be reached (his word 12-31 22:21: nearly the whole list of the lost ones was that)."""
    return r["state"] in ("failed", "skipped") and not r.get("no") and not r.get("came") and hf.lost(" ".join(str(r.get(k) or "") for k in ("said", "report", "why")))


def later(base, r: dict, why: str) -> None:
    """Its turn comes again: after an hour, then after longer and longer, a day at most."""
    n = r.get("misses", 0) + 1
    put(base, r["repo"], state="found", misses=n, later=time.time() + min(86400, 3600 * 2 ** min(n - 1, 5)), said=f"Hugging Face could not be reached ({n} time{'s' if n > 1 else ''}). It comes again by itself. {why[:120]}")


def mend(base) -> int:
    """Those an older version gave up for that reason alone come back into the line, once."""
    rows_ = [r for r in rows(base) if unreached(r)]
    if rows_:
        gone = {n for r in rows_ for n in names(r)}
        kept = {r["repo"] for r in rows_}
        store(base).change(lambda d: {"rows": [{**r, "state": "found" if r.get("quant") else "skipped", "said": "Hugging Face could not be reached before. It comes again.", "report": "", "later": 0} if r["repo"] in kept and r.get("quant") else r for r in d["rows"] if r["repo"] not in kept or r.get("quant")],
                                      "had": {k: v for k, v in (d.get("had") or {}).items() if k not in gone}, "looked": 0})      # one whose size is not known yet is found again by the next look
    return len(rows_)


def _over(r: dict) -> bool:
    return r["state"] in ("kept", "gone", "failed") or r["state"] == "skipped" and bool(r.get("no"))


def drop(base, repo: str) -> None:
    """Forgotten: it may come again."""
    def do(d: dict) -> dict:
        lost = {n for r in d["rows"] if r["repo"].lower() == repo.lower() for n in names(r)}
        return {"rows": [r for r in d["rows"] if r["repo"].lower() != repo.lower()], "had": {k: v for k, v in (d.get("had") or {}).items() if k not in lost}}
    store(base).change(do)


def now(base) -> dict | None:
    """The one that is under way."""
    return next((r for r in rows(base) if r["state"] in ("getting", "testing")), None)


def following(base) -> dict | None:
    """The next one: first those he named, then in the order of the list."""
    left = [r for r in rows(base) if r["state"] == "found" and r.get("quant") and r.get("later", 0) <= time.time()]
    return min(left, key=lambda r: (not r.get("his"), r.get("place", 99), r["at"])) if left else None


# ---------- who won ----------
def table(base, new: str, his: list[str], only: str = "") -> list[dict]:
    """For the page, while it is tested: each kind of work, how far it is, and the best of his beside it, on the same tests."""
    all_, out = model_roles.results(), []
    for role in model_roles.roles(base):
        if only and role["id"] != only or not role["tests"]:
            continue
        a = model_roles._of(all_, new, role["tests"])
        row = {"role": role["name"], "about": role.get("about", ""), "done": len(a), "of": len(role["tests"]), "right": round(100 * _score(a)) if a else None, "was": None, "than": ""}
        for m in his:
            d = {t: x for t, x in model_roles._of(all_, m, role["tests"]).items() if not a or t in a}
            if d and (row["was"] is None or _score(d) * 100 > row["was"]):
                row.update(was=round(100 * _score(d)), than=m)
        out.append(row)
    return out


def _score(did: dict) -> float:
    return sum(x["right"] for x in did.values()) / len(did)


def compare(base, new: str, his: list[str], speeds: dict[str, float], only: str = "") -> dict:
    """new against the best of his models, kind of work by kind of work. only: the one kind a slow model was fetched for.
    {"better": [...], "worse": [...], "same": [...], "faster": times or 0, "keep": bool, "left": kinds without enough tests}"""
    all_ = model_roles.results()
    out = {"better": [], "worse": [], "same": [], "left": [], "faster": 0.0, "keep": False}
    mine, theirs, tests, roles = 0.0, 0.0, 0, [r for r in model_roles.roles(base) if not only or r["id"] == only]
    # "better at something" is asked once for each kind of work, and chance would win one of six far too often. So the kinds share one half of the 5%, all short tests together get the other
    among = 1 if only else 2 * len(roles)
    for role in roles:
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
        if look := model_roles.short_look(a, d):      # only the questions both have answered
            got, was = max(0, look["a"]), max(0, look["b"])
        line = {"role": role["name"], "right": round(100 * got), "was": round(100 * was), "than": m, "minutes": round(sum(a[t]["minutes"] for t in same)), "minutes_was": round(sum(d[t]["minutes"] for t in same)), "tests": look["n"] if look else len(same), "short": bool(look)}
        how = model_roles.better(role, a, d, among)
        out["better" if how > 0 else "worse" if how < 0 else "same"].append(line)
        mine, theirs, tests = mine + got * len(same), theirs + was * len(same), tests + len(same)
    if not only and (line := _together(all_, new, his)):
        out["better" if line["how"] > 0 else "worse"].append(line)
    top = max((speeds.get(m) or 0 for m in his), default=0)
    if speeds.get(new) and top:
        out["faster"] = round(speeds[new] / top, 2)
    near = tests and mine / tests >= theirs / tests - 2 * model_roles.CLOSE
    out["keep"] = bool(out["better"]) or bool(near and out["faster"] >= FASTER)      # a tiny one is always quick: quick alone counts only when it is about as clever
    return out


def _together(all_: list[dict], new: str, his: list[str]) -> dict | None:
    """All short tests in one: more questions, so a smaller difference shows. Against the best of his in it. None = no difference is shown."""
    tests = [("short", k) for k in TEXT]
    a = model_roles._of(all_, new, tests)
    rest = {m: d for m in his if len(d := model_roles._of(all_, m, tests)) == len(tests)}
    if len(a) < len(tests) or not rest:
        return None
    m = max(rest, key=lambda m: _score(rest[m]))
    look = model_roles.short_look(a, rest[m], 2)
    return {"role": "all short tests together", "right": round(100 * look["a"]), "was": round(100 * look["b"]), "than": m, "minutes": round(sum(x["minutes"] for x in a.values())), "minutes_was": round(sum(x["minutes"] for x in rest[m].values())), "tests": look["n"], "short": True, "how": look["how"]} if look["how"] else None


def lost_already(base, new: str, his: list[str]) -> str:
    """After a few tests: is it so far behind that the rest is wasted? "" = go on."""
    all_, tests = model_roles.results(), [t for r in model_roles.roles(base) for t in r["tests"]]
    a = model_roles._of(all_, new, tests)
    if any(_lost_short(a, model_roles._of(all_, m, tests)) for m in his):
        return f"far behind after {sum(len(x['points']) for x in a.values() if 'points' in x)} short tests"
    if len(a) < EARLY:
        return ""
    gaps = [(_score({t: d[t] for t in same}) - _score({t: a[t] for t in same}), len(same)) for m in his if len(same := [t for t in a if t in (d := model_roles._of(all_, m, tests))]) >= EARLY]
    return f"far behind after {len(a)} tests" if gaps and max(gaps)[0] >= FAR else ""


def _lost_short(a: dict, b: dict) -> bool:
    """After two kinds of work: so far behind that chance is as good as out of the question."""
    look = model_roles.short_look(a, b)
    return bool(look and sum("points" in x and t in b for t, x in a.items()) >= 2 and look["b"] - look["a"] >= FAR and look["p"] < .001)


def words(c: dict, label) -> str:
    """The report in plain words. label(key) -> name."""
    def line(x: dict) -> str:
        return f"{x['role']}: {x['right']} % right instead of {x['was']} %, {x['minutes']} minutes instead of {x['minutes_was']} ({x['tests']} {'questions' if x.get('short') else 'tests'}, against {label(x['than'])})"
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
