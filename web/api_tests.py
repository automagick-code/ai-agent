"""Page Models, Tests: every kind of work with its questions, what each model answered, what runs now and what comes next, switches, and his own tests (core/short, core/short/own.py)."""
from __future__ import annotations

import json

from core import which_copy
from core.short import bank, calib, own, report, score, store, table

from . import api, api_bench, idle_tests, keep_testing, short_run

NEXT = 12


def _title(id_: str, names: dict) -> str:
    return names.get(id_) or id_.split(".")[1].replace("_", " ").capitalize()


def _now(app) -> dict:
    """What runs at this moment, in this copy, whoever started it."""
    st = api_bench._state
    if not st["running"]:
        return {"text": ""}
    short = st.get("part") == "short"
    return {"text": str(st["now"] or ""), "short": short, "done": st["done"], "total": st["total"], "stopping": bool(st["stop"]), "model": short_run.model(app)["label"]}


def _next(app, who: dict) -> tuple[list[dict], str]:
    """What comes by itself, in this order, and what it waits for."""
    if which_copy.workshop(app.base):
        now = table.now()
        rows = [{"model": who["label"], "what": bank.KINDS[k][0], "left": n} for k in bank.KINDS if who["key"] and (n := len(now.left(who["key"], k))) and (k not in bank.EYES or short_run.sees(app))]
        look = keep_testing.view(app)
        return rows[:NEXT], "\"Keep testing\" is off." if not look["on"] else f"Waits: {look['why']}." if look["why"] else ""
    label = {q["key"]: f"{m['name']} \u00b7 {q['quant']}" for m in app.get_scan()["models"] for q in m["quants"]}
    rows = [{"model": label.get(key, key), "what": "Speed test" if kind == "speed" else bank.KINDS.get(name, (name,))[0]} for key, kind, name in idle_tests.missing(app)]
    why = "" if idle_tests.on(app) else "off"
    return rows[:NEXT] + ([{"more": len(rows) - NEXT}] if len(rows) > NEXT else []), why or (f"Waits: {said}." if (said := idle_tests.busy(app)) else "")


def _case(t: table.Table, id_: str, names: dict, off: list) -> dict:
    by = [{"model": t.label[m], "right": sum(p == 1 for p in got), "of": len(got)} for m in t.models() if (got := [p for (c, _s), p in t.points[m].items() if c == id_])]
    why = t.aside.get(id_, "")
    return {"id": id_, "name": _title(id_, names), "level": bank.CASES[id_].level, "own": own.mine(id_), "on": why != "off", "aside": calib.SAY[why] if why and why != "off" else "", "by": by}


def get(app, req):
    if (id_ := req["query"].get("case")):
        return detail(id_, req["query"].get("seed") or 1)
    bank.all_()
    t, who, names, his = table.now(), short_run.model(app), own.titles(), store.cases_file().load()
    ready = who["state"] == "ready"
    sees = ready and short_run.sees(app)
    kinds = []
    for k, (name, about) in bank.KINDS.items():
        rows = t.order(k)
        kinds.append({"id": k, "name": name, "about": about, "own": k.startswith("own_"), "on": k not in his["kinds_off"], "eyes": k in bank.EYES, "models": rows, "say": report.say(t, [k], name.lower(), rows) if len(rows) > 1 else "",
                      "left": short_run.seconds_left(who["key"], [k]) if ready and (sees or k not in bank.EYES) else 0, "cases": [_case(t, c, names, his["off"]) for c in bank.of(k)]})
    rows, waits = _next(app, who)
    return {"kinds": kinds, "together": report.together(t), "seeds": score.BASE, "most": score.MOST, "model": who["label"] if ready else "", "now": _now(app), "next": rows, "waits": waits, "error": api_bench._state["error"], "how": own.HOW,
            "workshop": which_copy.workshop(app.base)}


def _shown(x) -> str:
    """A right answer or a call of a tool, as he can read it."""
    if isinstance(x, str):
        return x
    if isinstance(x, dict) and "calls" in x:
        return "\n".join([*([x["text"]] if x.get("text") else []), *(f"{c['name']}({', '.join(f'{k}: {v}' for k, v in c['args'].items()) if isinstance(c['args'], dict) else c['args']})" for c in x["calls"])]) or "(no tool, only an answer)"
    if isinstance(x, dict):
        return "\n".join(f"{k}: {', '.join(map(str, v)) if isinstance(v, list) and all(isinstance(i, (str, int, float)) for i in v) else json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v}" for k, v in x.items())
    return json.dumps(x, ensure_ascii=False)


def _said(r: dict) -> str:
    got = bank.found_json(r["answer"]) if r["answer"].lstrip().startswith("{") else None
    return _shown(got) if isinstance(got, dict) else _shown({"text": r["answer"], "calls": r["calls"]}) if r["calls"] else r["answer"] or "(nothing)"


def detail(id_: str, seed) -> dict:
    """One question as the models get it, the right answer, and what each of them said."""
    if id_ not in bank.all_():
        raise ValueError("There is no such test.")
    seed = min(score.MOST, max(1, int(seed)))
    q, rows = bank.make(id_, seed), [r for r in store.rows() if r["case"] == id_ and r["seed"] == seed and r.get("try", 1) == 1]
    return {"id": id_, "seed": seed, "seeds": 1 if own.mine(id_) else score.BASE, "system": q.system, "before": [f"{m.get('role')}: {m.get('content') or _shown({'calls': [{'name': c['function']['name'], 'args': c['function']['arguments']} for c in m.get('tool_calls') or []]})}" for m in q.before],
            "text": bank.asked(q), "tools": [t["function"]["name"] for t in q.tools or []], "picture": q.picture, "right": _shown(q.good), "own": own.one(id_),
            "answers": [{"model": r["label"], "points": r["points"], "why": r["why"], "said": _said(r), "seconds": r["seconds"]} for r in sorted(rows, key=lambda r: -r["points"])]}


def post(app, req):
    """{on|off: case or kind} | {run: [kinds]} | {stop: true} | {kind: {...}} | {test: {...}} | {drop: id}."""
    b = req["body"]
    if b.get("stop") is True:
        api_bench.stop(app, req)
    elif isinstance(b.get("run"), list):
        only = [k for k in bank.KINDS if k in b["run"]]
        api_bench.start(app, {"body": {"part": "short", "only": only or list(bank.KINDS), "use": {"by_hand": True}}})
    elif isinstance(b.get("kind"), dict):
        own.keep_kind(b["kind"])
    elif isinstance(b.get("test"), dict):
        return {**get(app, {"query": {}}), "kept": own.keep_test(b["test"])}
    elif b.get("drop"):
        own.drop(str(b["drop"]))
    elif (id_ := str(b.get("on") or b.get("off") or "")):
        on = bool(b.get("on"))
        if id_ in bank.KINDS:
            store.cases_file().change(lambda d: {"kinds_off": sorted({*d["kinds_off"]} - {id_} if on else {*d["kinds_off"], id_})})
        elif id_ in bank.all_():
            aside = table.now().aside.get(id_, "")
            store.cases_file().change(lambda d: {"off": sorted({*d["off"]} - {id_} if on else {*d["off"], id_}), "back": sorted({*d["back"], id_} if on and aside not in ("", "off") else {*d["back"]} - ({id_} if not on else set()))})
        else:
            raise ValueError("There is no such test.")
    else:
        raise ValueError("Nothing to do.")
    return get(app, {"query": {}})


def picture(app, req):
    from core.short.sight_1 import DIR, pages
    name = req["query"].get("name", "")
    if name not in pages():
        raise ValueError("There is no such picture.")
    return api.File((DIR / f"{name}.jpg").read_bytes(), "image/jpeg")


ROUTES = {("GET", "/api/tests"): get, ("POST", "/api/tests"): post, ("GET", "/api/tests/picture"): picture}
