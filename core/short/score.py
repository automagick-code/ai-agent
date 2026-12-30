"""IS ONE MODEL REALLY BETTER? Honest arithmetic for the short tests.
- The range beside a score is Wilson's 95% interval on the number of answers. Not a bootstrap: at 0 and at 100% right a bootstrap says "plus/minus nothing", and Wilson does not. It says how far the number would jump about with other seeds of these cases.
- Two models are compared only on the very same questions, case by case. The test is an exact sign flip over cases: were they equal, each case would favor one or the other like a coin, by as much as it did. All ways the coins could have fallen are counted. A case is one coin, not three: three seeds of one case are not three independent things.
- There are two looks, after 3 seeds and after 8. Looking twice doubles the chance to be fooled, so each look gets a part of the 5%. "among": so many comparisons are made at once; each gets its share."""
from __future__ import annotations

from collections import defaultdict

BASE, MOST = 3, 8                                     # seeds for everybody; seeds when it is close
FIRST, LAST = .02, .03                                # the two parts of the 5%
THERE = .8                                            # so much of the questions both have to have answered
CLOSE = .04                                           # nearer than this after the first look: five more seeds would not tell either


def wilson(right: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 1.0
    p, zz = min(max(right / n, 0), 1), z * z
    mid, half = (p + zz / (2 * n)) / (1 + zz / n), z * ((p * (1 - p) + zz / (4 * n)) / n) ** .5 / (1 + zz / n)
    return max(0.0, mid - half), min(1.0, mid + half)


def by_chance(gaps: list[int]) -> float:
    """How often equal models would differ at least this much in the sum. gaps: one whole number for each case."""
    gaps = [abs(g) for g in gaps if g], abs(sum(gaps))
    ways = {0: 1}
    for g in gaps[0]:
        new: dict[int, int] = defaultdict(int)
        for s, n in ways.items():
            new[s + g] += n
            new[s - g] += n
        ways = new
    return sum(n for s, n in ways.items() if abs(s) >= gaps[1]) / 2 ** len(gaps[0])


def _look(a: dict, b: dict, cases: set[str], seeds: int) -> dict | None:
    """a, b: {(case, seed): points}. None = too few answers from both."""
    same = [k for k in a if k in b and k[0] in cases and k[1] <= seeds]
    if not cases or len(same) < THERE * len(cases) * seeds:
        return None
    gaps: dict[str, float] = defaultdict(float)
    for k in same:
        gaps[k[0]] += a[k] - b[k]
    return {"n": len(same), "a": sum(a[k] for k in same) / len(same), "b": sum(b[k] for k in same) / len(same), "p": by_chance([round(2 * g) for g in gaps.values()])}


def compare(a: dict, b: dict, cases: set[str], among: int = 1) -> dict:
    """{"how": 1 (a) | -1 (b) | 0, "enough", "more": five more seeds could tell, "n", "a", "b", "p"}. a and b in the answer: share of the points on the same questions."""
    first = _look(a, b, cases, BASE)
    if not first:
        return {"how": 0, "enough": False, "more": False, "n": 0, "a": 0, "b": 0, "p": 1}
    last = _look(a, b, cases, MOST)
    now = last or first
    gap = now["a"] - now["b"]
    sure = last and last["p"] <= LAST / among or first["p"] <= FIRST / among and gap * (first["a"] - first["b"]) > 0
    return {**now, "how": (1 if gap > 0 else -1) if sure and gap else 0, "enough": True, "more": not last and not sure and abs(gap) >= CLOSE}
