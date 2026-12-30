"""WHICH OF HIS MODELS ARE WORTH KEEPING: the table on the page Models, Model management. Only his own tests (core/model_roles.py) and the speed test count, never what a maker claims.
"could go" is only said when ONE other model of his did the same tests, is as good or better at every kind of work, better at one at least, and about as fast. Tests missing = "not compared yet"."""
from __future__ import annotations

from . import model_roles

AS_FAST = .9


def _enough(role: dict, a: dict, b: dict) -> bool:
    return 2 * len([t for t in a if t in b]) >= len(role["tests"])


def beats(roles: list[dict], did: dict, x: str, m: str, speeds: dict, sees: set) -> list[dict] | None:
    """The numbers, when x can stand in for m at everything; else None."""
    if not roles or m in sees and x not in sees or not speeds.get(x) or not speeds.get(m) or speeds[x] < AS_FAST * speeds[m]:
        return None
    out = []
    for r in roles:
        a, b = did[x][r["id"]], did[m][r["id"]]
        if not _enough(r, a, b) or (how := model_roles.better(r, a, b)) < 0 or not model_roles.as_good(r, a, b):
            return None
        same = [t for t in a if t in b]
        out.append({"role": r["name"], "right": round(100 * sum(a[t]["right"] for t in same) / len(same)), "was": round(100 * sum(b[t]["right"] for t in same) / len(same)), "better": how > 0})
    return out if any(x["better"] for x in out) else None


def _going(keys: list[str], over: dict[str, dict], star: str) -> set[str]:
    """Which could go: never one whose better one goes too."""
    stay = set(keys)
    for m in sorted(keys, key=lambda k: -len(over[k])):
        if m != star and any(x in stay for x in over[m]):
            stay.discard(m)
    for m in keys:
        if m not in stay and not any(x in stay for x in over[m]):
            stay.add(m)
    return set(keys) - stay


def table(base, models: list[dict], speeds: dict[str, float], star: str, label) -> list[dict]:
    """models: [{"key", "talks", "sees"}]. -> [{key, best: [...], right, tests, all, last, speed, advice: keep|go|open, why}]"""
    rows, roles = model_roles.results(), model_roles.roles(base)
    keys, sees = [m["key"] for m in models if m["talks"]], {m["key"] for m in models if m["sees"]}
    did = {k: {r["id"]: model_roles._of(rows, k, r["tests"]) for r in roles} for k in keys}
    over = {m: {x: got for x in keys if x != m and (got := beats(roles, did, x, m, speeds, sees))} for m in keys}
    going, all_ = _going(keys, over, star), {" ".join(t) for r in roles for t in r["tests"]}
    out = []
    for m in models:
        k = m["key"]
        line = {"key": k, "best": [], "right": None, "tests": 0, "all": len(all_), "last": max((r["at"] for r in rows if r["model"] == k and r.get("at")), default=0), "speed": speeds.get(k), "advice": "keep", "why": ""}
        out.append(line)
        if not m["talks"]:
            line["why"] = "It only compares meanings for other programs, it does no jobs. It is not tested."
            continue
        mine = {t: x for r in did[k].values() for t, x in r.items()}
        line["tests"], line["right"] = len(mine), round(100 * sum(x["right"] for x in mine.values()) / len(mine)) if mine else None
        met = {r["id"]: [x for x in keys if x != k and _enough(r, did[k][r["id"]], did[x][r["id"]]) and did[k][r["id"]]] for r in roles}
        how = {r["id"]: [model_roles.better(r, did[k][r["id"]], did[x][r["id"]]) for x in met[r["id"]]] for r in roles}
        line["best"] = [r["name"] for r in roles if any(h > 0 for h in how[r["id"]]) and min(how[r["id"]]) >= 0]
        if over[k] and (k == star or k in going):
            x = max((x for x in over[k] if x not in going), key=lambda x: sum(l["right"] for l in over[k][x]), default="")
            got = over[k].get(x) or []
            beaten = f"{label(x)} is {'better at everything' if all(l['better'] for l in got) else 'as good or better at everything'}: " + ", ".join(f"{l['role']} {l['right']}% instead of {l['was']}%" for l in got) + f". It writes {speeds[x]:g} tokens a second instead of {speeds[k]:g}." if x else ""
        if k == star:
            line["why"] = "Your starred model." + (f" But {beaten} Maybe star that one." if over[k] and beaten else "")
        elif k in going:
            line.update(advice="go", than=x, why=beaten)
        elif line["best"]:
            line["why"] = f"The best you have at {', '.join(line['best'])}."
        elif len(keys) > 1 and any(not met[r["id"]] for r in roles) or not line["speed"]:
            left = len(all_) - len(mine)
            line.update(advice="open", why=" ".join(filter(None, (f"{left} of {len(all_)} tests are missing." if left else "", "" if line["speed"] else "Its speed is not measured yet.", "" if left or not line["speed"] else "Your other models have not done the same tests."))))
        else:
            line["why"] = "No other model beats it at everything."
    return out
