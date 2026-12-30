"""WHICH CASES ARE GOOD FOR ANYTHING? Reckoned from the answers, never set by hand once and for all. A case that every model always gets right, or always wrong, tells nothing about the difference between models; one at which all of them flip a coin only makes noise. Such cases are put aside: they stand on the page with the reason, can be brought back, and a new model still gets each of them once. The moment one of them answers otherwise, the case is back by itself."""
from __future__ import annotations

from collections import defaultdict

ONE, ALL, MODELS = 3, 10, 2                           # answers of a model until it counts; of all together; models
COIN, COIN_RUNS = (.25, .75), 6                       # a coin: every model lies in between, after at least so many answers each
SAY = {"easy": "every model gets it right every time", "hard": "no model ever gets it right", "coin": "every model gets it right only now and then, like tossing a coin", "off": "you put it aside"}


def cases(rows: list[dict]) -> dict[str, dict]:
    """case -> {"runs", "models", "right", "by": {model: share right}, "asked_twice", "flips", "apart"}"""
    by: dict = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["case"]][r["model"]].append(r)
    out = {}
    for case, models in by.items():
        all_ = [r for rs in models.values() for r in rs]
        share = {m: sum(r["points"] == 1 for r in rs) / len(rs) for m, rs in models.items()}
        same: dict = defaultdict(set)
        for r in all_:
            same[(r["model"], r["seed"])].add((r.get("try", 1), r["points"] == 1))
        twice = [s for s in same.values() if len({t for t, _ in s}) > 1]
        full = [share[m] for m, rs in models.items() if len(rs) >= ONE]
        out[case] = {"runs": len(all_), "models": len(models), "right": sum(r["points"] == 1 for r in all_) / len(all_), "by": share, "count": {m: len(rs) for m, rs in models.items()}, "asked_twice": len(twice), "flips": sum(len({ok for _, ok in s}) > 1 for s in twice), "apart": max(full) - min(full) if len(full) > 1 else None}
    return out


def why_aside(c: dict | None) -> str:
    """"" = it counts. c: a line of cases()."""
    if not c or c["runs"] < ALL or sum(n >= ONE for n in c["count"].values()) < MODELS:
        return ""
    if c["right"] in (0, 1):
        return "easy" if c["right"] else "hard"
    long = [m for m, n in c["count"].items() if n >= COIN_RUNS]
    return "coin" if len(long) >= MODELS and len(long) == len(c["by"]) and all(COIN[0] <= c["by"][m] <= COIN[1] for m in long) and max(c["by"].values()) - min(c["by"].values()) < .3 else ""
