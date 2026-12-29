"""WHO IS TRIED NEXT in the model race: the one with the best chance to beat a model he has at something (his word 12-28 20:08). Benchmark numbers of the makers (core/race_marks.py), how new it is, and what he is after.
It is only the order of the line. What stays is decided by his own tests alone."""
from __future__ import annotations

import re
import time

from . import race_pick

MOST = 20                                             # points of a benchmark that count at most: more is mostly another way of measuring
SIGNS = 3                                             # a difference smaller than this says nothing


def name_of(repo: str) -> str:
    return re.sub(r"[-_.]GGUF$", "", repo.rsplit("/", 1)[-1], flags=re.I)


def generation(name: str) -> tuple[str, float] | None:
    """Qwen4-35B-A3B -> ("qwen", 4), Gemma-4-12B -> ("gemma", 4). None = its name has no number for its generation."""
    m = re.match(r"([a-z][a-z_-]*?)[-_ ]?v?(\d{1,2}(?:\.\d{1,2})?)(?![\d.]*[bmk]\b)(?=[-_ ]|$)", race_pick.family(name))
    return (m[1].strip("-_"), float(m[2])) if m else None


def against(new: list[dict], mine: dict[str, list[dict]]) -> dict[str, dict]:
    """kind of work -> {"points": mean difference to the best of his, "name", "than", "by": the clearest one}. mine: name -> marks."""
    out: dict[str, list] = {}
    for m in new:
        his = [(o["value"], who) for who, marks in mine.items() for o in marks if o["key"] == m["key"]]
        if his:
            top, who = max(his)
            out.setdefault(m["kind"], []).append((m["value"] - top, m, who))
    return {k: {"points": sum(x[0] for x in v) / len(v), "n": len(v), **dict(zip(("by", "mark", "than"), max(v, key=lambda x: x[0])))} for k, v in out.items()}


def rate(row: dict, new: dict, mine: dict[str, list[dict]], today: float | None = None) -> tuple[float, str]:
    """(points, the reason in plain words). row: a line of the race; new: race_marks.of() of it; mine: marks of his models by name."""
    points, why = 0.0, []
    here, gens = generation(name_of(row["repo"])), {n: generation(n) for n in mine}
    older = [n for n, g in gens.items() if here and g and g[0] == here[0] and g[1] < here[1]]
    if older:
        points += 8
        why.append(f"a newer generation of your {older[0]}")
    try:
        days = ((today or time.time()) - time.mktime(time.strptime(row.get("made") or new.get("made") or "", "%Y-%m-%d"))) / 86400
        points += 5 if days < 30 else 3 if days < 75 else 0
        if days < 30 and not older:
            why.append("out for less than a month")
    except ValueError:
        pass
    kinds = against(new.get("marks") or [], mine)
    if kinds:
        best = max(kinds.values(), key=lambda k: k["points"])
        points += max(-MOST, min(MOST, best["points"])) / 2
        by, mark = best["by"], best["mark"]
        called = mark["name"] + (f" ({mark['setting']})" if mark["setting"] else "")
        what = next(k for k, v in kinds.items() if v is best)
        if by >= SIGNS and best["points"] > 0:
            why.append(f"{by:.0f} points higher on {called} than your {best['than']} ({what})")
        elif best["points"] <= -SIGNS:
            why.append(f"its maker's numbers are lower than those of your {best['than']}: {called} {mark['value']:g}")
        else:
            why.append(f"about the same numbers as your {best['than']}")
    else:
        why.append("no benchmark numbers that can be compared with yours" if new.get("marks") else "its page has no benchmark numbers that can be read")
    points += 6 if row.get("wished") else 0
    points -= 4 if row.get("slow") else 0
    said = ", and ".join(filter(None, (", ".join(why[:-1]), why[-1])))
    return points, said[0].upper() + said[1:]
