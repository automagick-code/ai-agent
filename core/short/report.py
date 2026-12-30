"""The short tests in words: for the page (view, sentences) and for reading (a run with every answer that was not right; the calibration)."""
from __future__ import annotations

import json

from . import bank, calib, score
from .table import Table, now


def pct(x: float) -> str:
    return f"{round(100 * x)}%"


def _names(rows: list[str]) -> str:
    return rows[0] if len(rows) == 1 else ", ".join(rows[:-1]) + " and " + rows[-1]


def say(t: Table, kinds: list[str], name: str, rows: list[dict]) -> str:
    """Who is better, or that nobody can say it. rows: the lines of these models, the best first."""
    full = [x for x in rows if x["whole"]]
    if len(full) < 2:
        return "Not enough runs yet to compare." + (f" Only {full[0]['label']} has answered enough questions." if full else "")
    top = full[0]
    looks = [(x, t.versus(top["key"], x["key"], kinds)) for x in full[1:]]
    beaten, same = [(x, v) for x, v in looks if v["how"] > 0], [(x, v) for x, v in looks if v["how"] <= 0]
    out = []
    if beaten:
        out.append(f"{top['label']} is better at {name} than " + _names([f"{x['label']} ({pct(max(0, v['a']))} against {pct(max(0, v['b']))} on the same questions)" for x, v in beaten]) + ".")
    if same:
        out.append(f"No real difference between {top['label']} and " + _names([x["label"] for x, _v in same]) + (": what there is can be chance." if len(same) == 1 else ": what there is between them can be chance."))
        if any(v["more"] for _x, v in same):
            out.append(f"It is close, so {score.MOST - score.BASE} more rounds are run.")
    return " ".join(out)


def together(t: Table) -> dict:
    """All kinds at once: far more questions, so smaller differences show."""
    kinds = list(bank.KINDS)
    rows = []
    for m in t.models():
        lines = [x for k in kinds if (x := t.line(m, k))]
        if lines and all(t.whole(m, k) for k in kinds):
            n = sum(x["runs"] for x in lines)
            mean = max(0, sum(x["right"] for x in lines) / len(lines))      # each kind weighs the same, also the one with more rounds
            low, high = score.wilson(mean * n, n)
            rows.append({"key": m, "label": t.label[m], "right": mean, "low": low, "high": high, "runs": n, "seconds": sum(x["seconds"] * x["runs"] for x in lines) / n, "whole": True, "made_up": 0, "done": n, "of": n})
    rows.sort(key=lambda x: -x["right"])
    return {"id": "all", "name": "Everything together", "about": "All kinds in one number. Many more questions, so smaller differences can be seen here.", "models": rows, "say": say(t, kinds, "everything together", rows) if len(rows) > 1 else "Not enough runs yet to compare: at least two models have to have done all kinds."}


def view() -> dict:
    t = now()
    out = []
    for kind, (name, about) in bank.KINDS.items():
        rows = t.order(kind)
        out.append({"id": kind, "name": name, "about": about, "cases": len(t.active(kind)), "models": rows, "say": say(t, [kind], name.lower(), rows), "aside": [{"id": c, "name": c.split(".")[1].replace("_", " "), "why": calib.SAY[why], "his": why == "off"} for c, why in t.aside.items() if c.startswith(kind + ".")]})
    return {"kinds": out, "together": together(t), "seeds": score.BASE, "most": score.MOST}


def _said(r: dict) -> str:
    return r["answer"] or "\n".join(json.dumps(c, ensure_ascii=False) for c in r["calls"]) or "(nothing)"


def run(who: dict, did: list[dict], failed: list, how: str, seconds: float, only) -> str:
    """One run. The line "## short tests ..." is read by web/keep_testing.py."""
    right = sum(r["points"] == 1 for r in did)
    out = [f"# Short tests with {who['label']}", "", f"## {'+'.join(only)}: {right} of {len(did)} right; {how}, {seconds:.0f} s", f"llama.cpp: {who['build'] or 'not known'}. On average {sum(r['seconds'] for r in did) / len(did):.0f} s and {sum(r['tokens'] for r in did) / len(did):.0f} tokens for one." if did else "No question was answered.", ""]
    out += [f"- NOT COUNTED {c} seed {s}: {why}" for c, s, why in failed]
    by: dict = {}
    for r in did:
        by.setdefault(r["case"], []).append(r)
    out += ["", "| Case | Level | Right | Seconds | Tokens |", "|---|---|---|---|---|"] + [f"| {c} | {bank.CASES[c].level} | {sum(r['points'] == 1 for r in rs)} of {len(rs)}{', made up ' + str(n) if (n := sum(r['points'] < 0 for r in rs)) else ''} | {sum(r['seconds'] for r in rs) / len(rs):.0f} | {sum(r['tokens'] for r in rs) / len(rs):.0f} |" for c, rs in by.items()]
    out += ["", calibration(), "", "# What was not right, to be read"]
    for r in sorted((r for r in did if r["points"] < 1), key=lambda r: r["case"]):
        q = bank.make(r["case"], r["seed"])
        before = "".join(f"\n[{m['role']}] {m.get('content') or json.dumps(m.get('tool_calls'), ensure_ascii=False)}" for m in q.before)
        out += ["", f"## {r['case']}, seed {r['seed']}" + (f", try {r['try']}" if r["try"] > 1 else "") + f" ({r['seconds']:.0f} s, {r['tokens']} tokens)", f"VERDICT: {r['points']:g} points. {r['why']}", "", "~~~", f"QUESTION:{before}\n{bank.asked(q)}", "~~~", "~~~", f"ANSWER:\n{_said(r)}", "~~~", "~~~", f"RIGHT WOULD BE, for example:\n{q.good if isinstance(q.good, str) else json.dumps(q.good, ensure_ascii=False)}", "~~~", "~~~", f"THE END OF ITS THINKING:\n{r.get('think') or '(none)'}", "~~~"]
    return "\n".join(out) + "\n"


def calibration() -> str:
    """Every case over all models and runs."""
    t = now()
    out = ["# The cases over all models and runs", "Apart: how far the best and the worst model lie from each other. Other answer: the same question asked twice, right once and wrong once.", "", "| Case | Level | Answers | Models | Right | Apart | Other answer | Put aside |", "|---|---|---|---|---|---|---|---|"]
    for id_, c in bank.all_().items():
        if s := t.cases.get(id_):
            out.append(f"| {id_} | {c.level} | {s['runs']} | {s['models']} | {pct(s['right'])} | {'-' if s['apart'] is None else pct(s['apart'])} | {str(s['flips']) + ' of ' + str(s['asked_twice']) if s['asked_twice'] else '-'} | {t.aside.get(id_, '')} |")
    return "\n".join(out)
