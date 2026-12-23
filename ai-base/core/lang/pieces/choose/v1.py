"""CHOOSE: one out of several, from facts. What counts, the options, a table with a source in every cell, the one gap that could change it, the pick, and the same question the other way round.
It writes only on the tray; what a person reads is made by TELL.
args: thing (what is chosen), wish, options (names, when known), matters (money, an installation, can not be undone: the user decides), failed (names that did not work)"""
from __future__ import annotations

from ...ask import B, N, Many, T, l, o, one
from ...engine import END, OUTCOMES, Loop, app, call, model

NAME, WHAT = "choose", "Picks one of several, with the reason, a second one, and what would change it"
WHY = "A table of options and what counts; the pick is asked twice, in two orders"
MOST = 6


def name(text) -> str:
    return " ".join(str(text or "").lower().split())


def begin(s):
    """The one that was picked before did not work: the second one, without asking everything again."""
    failed = {name(f) for f in s.args.get("failed") or []}
    for d in reversed(s.tray["decisions"]):
        if isinstance(d, dict) and name(d.get("thing")) == name(s.args.get("thing")):
            left = [x for x in [d.get("pick"), d.get("second"), *(d.get("order") or [])] if x and name(x) not in failed]
            if left:
                s.d["result"] = {**d, "pick": left[0], "second": left[1] if len(left) > 1 else "", "why": d["why"] if left[0] == d.get("pick") else f"{', '.join(s.args.get('failed') or [])} did not work, and this was the next best"}
                return "chosen before", left[0]
            break
    s.d["options"] = [{"name": x, "facts": []} for x in s.args.get("options") or []]
    return "new", ""


def facts(s, most: int = 60) -> Many:
    return Many(f"{f['id']}. {f['text']}" + (f" ({f['date']})" if f.get("date") else "") for f in s.tray["facts"][-most:])


def counts(s):
    """From the user's words and the tray. What he did not say is taken as usual, and that is said."""
    got = s.ask([f"The user wants: {s.args.get('wish') or s.job.d['wish']}", *(f"His rule: {r}" for r in s.job.d["rules"]), f"To be chosen: {s.args['thing']}", "What is known:", facts(s, 25), "",
                 "What must be looked at to choose well for this user? 2 to 5 things, the most important first.", "- name: in one to four words (price, runs on Windows, easy to learn).", "- must: true only for what he said himself or without which it is useless to him.",
                 "- said: true when he said it, false when you take it as usual.", "- unclear: one thing only he can know and that would change the choice completely, as a question to him; else \"\"."],
                o(points=l(o(name=T, must=B, said=B), 5, 1), unclear=T), think=True)
    s.d["points"] = [p for p in got.get("points") or [] if p.get("name")] or [{"name": "fits what the user wants", "must": True, "said": True}, {"name": "price", "must": False, "said": False}, {"name": "how easy it is", "must": False, "said": False}]
    if got.get("unclear") and s.args.get("matters"):  # only when a wrong choice costs something
        said = s.ask_user(got["unclear"])
        s.job.d["rules"].append(f"{got['unclear']} {said}")
    return "ok", ", ".join(("must: " if p.get("must") else "") + p["name"] for p in s.d["points"])


def options(s):
    ids = {f["id"] for f in s.tray["facts"]}
    failed = {name(f) for f in s.args.get("failed") or []}
    if len(s.d["options"]) < 2 or s.d.get("again"):
        got = s.ask([f"The user wants: {s.args.get('wish') or s.job.d['wish']}", f"To be chosen: {s.args['thing']}", "What was found:", facts(s), "",
                     f"Which real options stand in these facts? Up to {MOST}, the most fitting first. Real names, not kinds of things.", "- facts: the numbers of the facts about it."], o(options=l(o(name=T, facts=l(N, 8)), 8)))
        have = {name(x["name"]) for x in s.d["options"]}
        s.d["options"] += [{"name": x["name"], "facts": [n for n in x.get("facts") or [] if n in ids]} for x in got.get("options") or [] if x.get("name") and name(x["name"]) not in have
                           and ({n for n in x.get("facts") or []} & ids or name(x["name"]) in name(f"{s.args.get('wish')} {s.args['thing']} {s.job.d['wish']}"))]      # a name without a fact is a guess
    s.d["options"] = [x for i, x in enumerate(s.d["options"]) if name(x["name"]) not in failed and name(x["name"]) not in {name(y["name"]) for y in s.d["options"][:i]}][:MOST]
    if len(s.d["options"]) >= 2:
        return "enough", ", ".join(x["name"] for x in s.d["options"])
    return "too few", f"{len(s.d['options'])}"


def look_for_more(s) -> dict:
    s.d["again"] = True
    one_ = s.d["options"][0]["name"] if s.d["options"] else ""
    return {"question": f"Which options are there for this: {s.args['thing']}" + (f" (besides {one_})" if one_ else "") + f"? Wanted: {', '.join(p['name'] for p in s.d['points'][:4])}", "places": s.args.get("places") or ["web"]}


CELL = o(option=N, point=N, says=T, fits=one("yes", "no", "not known"), facts=l(N, 4))


def fill_table(s):
    """Every cell rests on a fact, or it is "not known"."""
    ids = {f["id"] for f in s.tray["facts"]}
    got = s.ask([f"The user wants: {s.args.get('wish') or s.job.d['wish']}", *(f"His rule: {r}" for r in s.job.d["rules"]), "Options:", *(f"{i}. {x['name']}" for i, x in enumerate(s.d["options"], 1)), "What counts:", *(f"{i}. {p['name']}{' (a must)' if p.get('must') else ''}" for i, p in enumerate(s.d["points"], 1)), "What was found:", facts(s), "",
                 "Fill in the table: one cell for every option and every thing that counts.", "- says: what the facts say, in a few words, with the figure.", "- fits: does it meet what the user wants? \"not known\" when no fact says it. Never from your own memory.", "- facts: the numbers of the facts it rests on."],
                o(cells=l(CELL, MOST * 5)), tokens=5000)
    table_ = [[{"says": "not known", "fits": "not known", "facts": []} for _p in s.d["points"]] for _x in s.d["options"]]
    for c in got.get("cells") or []:
        i, k = (c.get("option") or 0) - 1, (c.get("point") or 0) - 1
        rests = [n for n in c.get("facts") or [] if n in ids]
        if 0 <= i < len(table_) and 0 <= k < len(s.d["points"]) and rests and c.get("fits") != "not known":
            table_[i][k] = {"says": c.get("says") or "", "fits": c.get("fits") or "not known", "facts": rests}
    s.d["table"] = table_
    out = [i for i, row in enumerate(table_) if any(p.get("must") and c["fits"] == "no" for p, c in zip(s.d["points"], row))]
    s.d["out"] = [s.d["options"][i]["name"] for i in out]
    if len(out) == len(table_):
        return "none fits", "every option breaks a must"
    asked = s.d.setdefault("gaps", [])
    gap = next(((s.d["options"][i]["name"], p["name"]) for i, row in enumerate(table_) if i not in out for p, c in zip(s.d["points"], row) if p.get("must") and c["fits"] == "not known" and [s.d["options"][i]["name"], p["name"]] not in asked), None)
    if gap and len(asked) < 2 and not s.args.get("no_more"):
        asked.append(list(gap))
        return "a gap", f"{gap[0]}: {gap[1]}?"
    return "ok", f"{sum(c['fits'] != 'not known' for row in table_ for c in row)} of {len(table_) * len(s.d['points'])} cells known" + (f"; out: {', '.join(s.d['out'])}" if out else "")


def shown(s, order) -> list[str]:
    return [f"{n}. {s.d['options'][i]['name']}: " + "; ".join(f"{p['name']}{' (must)' if p.get('must') else ''}: {c['says']} ({'fits' if c['fits'] == 'yes' else 'does not fit' if c['fits'] == 'no' else 'not known'})" for p, c in zip(s.d["points"], s.d["table"][i])) for n, i in enumerate(order, 1)]


def _pick(s, order, think: bool) -> dict:
    got = s.ask([f"The user wants: {s.args.get('wish') or s.job.d['wish']}", *(f"His rule: {r}" for r in s.job.d["rules"]), f"To be chosen: {s.args['thing']}", "The options:", *shown(s, order), "",
                 "Which one is best for this user? The things that count stand in order of importance.", "- best and second: their numbers.", "- why: the reason that counts for him, in one sentence.", "- against: what speaks against it. - change: what would have to be different for the second one to be better."],
                o(best=N, second=N, why=T, against=T, change=T), think=think, ok=lambda g: "" if 1 <= (g.get("best") or 0) <= len(order) else f"best is a number from 1 to {len(order)}")
    if not got:
        return {}
    second = got.get("second") or 0
    return {**got, "best": order[got["best"] - 1], "second": order[second - 1] if 1 <= second <= len(order) and second != got["best"] else None}


def pick(s):
    order = [i for i, x in enumerate(s.d["options"]) if x["name"] not in s.d.get("out", [])]
    first = _pick(s, order, True) if len(order) > 1 else {"best": order[0], "second": None, "why": "it is the only one that meets every must", "against": "", "change": ""}
    if not first:                                     # no usable answer: the one that fits most, and that is said
        score = lambda i: sum((len(s.d["points"]) - k) * (c["fits"] == "yes") for k, c in enumerate(s.d["table"][i]))   # noqa: E731
        order.sort(key=score, reverse=True)
        first = {"best": order[0], "second": order[1], "why": "it meets most of what counts", "against": "", "change": ""}
    s.d["first"] = first
    names = [x["name"] for x in s.d["options"]]
    rest = [i for i in order if i not in (first["best"], first["second"])]
    second = first["second"] if first["second"] is not None else (rest.pop(0) if rest else None)
    s.d["result"] = {"thing": s.args["thing"], "pick": names[first["best"]], "second": names[second] if second is not None else "", "why": first["why"], "against": first.get("against") or "", "change": first.get("change") or "",
                     "order": [names[i] for i in rest], "points": s.d["points"], "options": [{"name": x["name"], "cells": s.d["table"][i]} for i, x in enumerate(s.d["options"])], "usual": [p["name"] for p in s.d["points"] if not p.get("said")]}
    return ("two or more" if len(order) > 1 else "only one"), s.d["result"]["pick"]


def other_way(s):
    """The same question with the options the other way round: a pick that hangs on the order is no pick."""
    order = [i for i, x in enumerate(s.d["options"]) if x["name"] not in s.d.get("out", [])][::-1]
    again, r = _pick(s, order, False), s.d["result"]
    if again and again["best"] != s.d["first"]["best"]:
        r["tie"] = True
        r["second"] = s.d["options"][again["best"]]["name"]
        r["order"] = [n for n in r["order"] if n != r["second"]]
        r["second_why"] = again.get("why") or ""
        return "another one", f"{r['pick']} or {r['second']}"
    return "the same", r["pick"]


def ask_him(s):
    """Money, an installation, or something that can not be undone: he decides, with a recommendation in front of him."""
    r = s.d["result"]
    if not s.args.get("matters"):
        return "not needed", ""
    said = s.ask_user(f"For {s.args['thing']} I would take {r['pick']}: {r['why']}" + (f" Against it: {r['against']}." if r.get("against") else "") + (f"\nThe other one: {r['second']}." + (f" {r.get('second_why') or r.get('change') or ''}") if r["second"] else "") + "\nWhich one?", [r["pick"], *([r["second"]] if r["second"] else []), "none of them"], "choice")
    r["asked"] = True
    low = name(said)
    if low.startswith(("none", "no", "neither", "stop")):
        s.end("impossible", why="you wanted none of them", said_no=True)
        return "none", said
    if r["second"] and (name(r["second"]) in low or low in ("2", "the second", "second", "the other", "the other one")):
        r["pick"], r["second"], r["why"] = r["second"], r["pick"], "you chose it"
    elif name(r["pick"]) not in low and not low.startswith(("yes", "ok", "1", "the first", "first", "go", "sure", "you")):
        other = next((x["name"] for x in s.d["options"] if name(x["name"]) in low), said)
        r["pick"], r["why"] = other, "you chose it"
    return "chosen", r["pick"]


def loosen(s):
    """Every option breaks a must: which wish rules them out, and may it go?"""
    broken = {}
    for x, row in zip(s.d["options"], s.d["table"]):
        for p, c in zip(s.d["points"], row):
            if p.get("must") and c["fits"] == "no":
                broken.setdefault(p["name"], []).append(f"{x['name']} ({c['says']})")
    worst = max(broken, key=lambda n: len(broken[n]))
    s.d["broken"] = broken
    if not s.args.get("matters"):                     # advice: say it, and compare what there is without that must
        for p in s.d["points"]:
            p["must"] = False
        s.d["no_fit"] = f"None of them meets \"{worst}\": {'; '.join(broken[worst][:4])}"
        s.d["out"] = []
        return "go on", s.d["no_fit"]
    said = s.ask_user(f"None of the options for {s.args['thing']} meets \"{worst}\": {'; '.join(broken[worst][:4])}.\nMay I leave that wish out, or should I stop?", ["leave it out", "stop"], "choice")
    if name(said).startswith(("stop", "no")):
        s.end("impossible", why=f"no option meets \"{worst}\", and you did not want to drop that", said_no=True)
        return "stop", said
    s.d["points"] = [p for p in s.d["points"] if p["name"] != worst] or [{"name": "fits what the user wants", "must": False, "said": True}]
    return "without it", worst


def nothing(s):
    one_ = [x["name"] for x in s.d.get("options") or []]
    if one_:                                          # one is no choice, but it is an answer
        s.d["result"] = {"thing": s.args["thing"], "pick": one_[0], "second": "", "why": "it is the only one that was found", "against": "", "change": "", "order": [], "points": s.d.get("points", []), "options": [], "usual": []}
        return "one", one_[0]
    s.need("know", f"which options there are for {s.args['thing']}")
    return "none", ""


def close(s):
    if s.d.get("result") and s.out.get("is") != "impossible":
        r = s.d["result"]
        if s.d.get("no_fit"):
            r["no_fit"] = s.d["no_fit"]
        if not any(d is r or isinstance(d, dict) and d.get("pick") == r["pick"] and name(d.get("thing")) == name(r["thing"]) for d in s.tray["decisions"]):
            s.tray["decisions"].append(r)
        s.end("done", result=r["pick"], decision=r)
    elif not s.out:
        s.end("impossible", why=s.d.get("cut") or "no choice came out")
    return "ok", s.out["is"]


def table() -> Loop:
    more = {o_: "options" for o_ in OUTCOMES}
    return Loop(NAME, "Choose", WHAT, "begin", "close", 1, {
        "begin": app("Was this chosen before, and did that not work? Then the second one", begin, {"new": "counts", "chosen before": "close"}, 1, "close"),
        "counts": model("What counts for this user?", counts, {"ok": "options"}, 1, "options"),
        "options": model("Which options are there?", options, {"enough": "table", "too few": "more"}, 2, "nothing"),
        "more": call("Looks for more options, once", "look_into", look_for_more, more, 1, "nothing"),
        "table": model("What do the facts say about each one?", fill_table, {"ok": "pick", "a gap": "gap", "none fits": "loosen"}, 4, "pick"),
        "gap": call("Looks up just the one thing that could change it", "look_into", lambda s: {"question": f"{s.d['gaps'][-1][0]}: {s.d['gaps'][-1][1]}? ({s.args['thing']})", "places": s.args.get("places") or ["web"]}, {o_: "table" for o_ in OUTCOMES}, 2, "pick"),
        "loosen": app("Which wish rules all of them out?", loosen, {"go on": "pick", "without it": "table", "stop": "close"}, 2, "pick", uses="A question to you when it matters"),
        "pick": model("Which one is best for him?", pick, {"two or more": "other_way", "only one": "ask"}, 1, "close"),
        "other_way": model("The same question with the options the other way round", other_way, {"the same": "ask", "another one": "ask"}, 1, "ask"),
        "ask": app("Does it cost money, or can it not be undone? Then you decide", ask_him, {"not needed": "close", "chosen": "close", "none": "close"}, 1, "close", uses="A question to you"),
        "nothing": app("Too few options", nothing, {"one": "close", "none": "close"}, 1, "close"),
        "close": app("Notes the pick, the second one and the reason", close, {"ok": END}, 1, END),
    })
