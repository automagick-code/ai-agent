"""How well do the short tests tell models apart? Pretend models whose real skill is known are scored by core/short/score.py. By hand: python -m tests.short_sim
A model gets a question of a case right with a chance that depends on its skill, on how hard the case is, and on a liking of its own for this case. Skill = its share right over all such cases."""
from __future__ import annotations

import math
import random

from core.short import score

HARD, LIKING = 1.5, .5                                # how far cases lie apart, and how far a model's strong and weak cases do (logits)


def _chance(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _shift(skill: float) -> float:
    """The skill as a point on the scale of the cases, so that the mean over many cases is that share."""
    r = random.Random(1)
    spread = [r.gauss(0, math.hypot(HARD, LIKING)) for _ in range(3000)]
    low, high = -8.0, 8.0
    for _ in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if sum(_chance(mid + s) for s in spread) / 3000 < skill else (low, mid)
    return low


def duel(r: random.Random, a: float, b: float, cases: int) -> tuple[int, int]:
    """(who is called better: 1, -1 or 0; answers each has given). a, b: _shift(skill)."""
    hard = [r.gauss(0, HARD) for _ in range(cases)]
    p = [[_chance(s + h + r.gauss(0, LIKING)) for h in hard] for s in (a, b)]
    names = {str(c) for c in range(cases)}
    ask = lambda upto: [{(str(c), s): float(r.random() < q[c]) for c in range(cases) for s in range(1, upto + 1)} for q in p]      # noqa: E731
    x, y = ask(score.BASE)
    got = score.compare(x, y, names)
    if got["more"]:
        more = ask(score.MOST)
        for d, new in zip((x, y), more):
            d.update({k: v for k, v in new.items() if k[1] > score.BASE})
        got = score.compare(x, y, names)
    return got["how"], len(x)


def often(a: float, b: float, cases: int, times: int = 1000, seed: int = 7) -> dict:
    r, sa, sb = random.Random(seed), _shift(a), _shift(b)
    got = [duel(r, sa, sb, cases) for _ in range(times)]
    return {"first": sum(h > 0 for h, _n in got) / times, "second": sum(h < 0 for h, _n in got) / times, "answers": sum(n for _h, n in got) / times}


if __name__ == "__main__":
    for label, cases in (("one kind, 16 cases", 16), ("one kind, 10 cases left", 10), ("all kinds, 109 cases", 109)):
        for a, b in ((.6, .6), (.7, .7), (.8, .8), (.7, .6), (.8, .7), (.8, .6)):
            x = often(a, b, cases, 2000 if cases < 50 else 600)
            print(f"{label}: {a:.0%} against {b:.0%}: first better {x['first']:.1%}, second better {x['second']:.1%}, {x['answers']:.0f} answers each")
