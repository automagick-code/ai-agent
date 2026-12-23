"""LOOK INTO: one question, looked up in one place after the other. The looking itself is the tested loop of core/loops/find.py (search, pick, read, judge, other words);
this piece says where, takes the facts onto the tray, notices a question that rests on something false, and ends in one of the five.
args: question, places (["files", "web", "pc"]), depth (quick | thorough), rules, claims (what the user takes for granted: only then it is checked)"""
from __future__ import annotations

from ....loops import engine as old
from ....loops import find
from ... import places
from ...ask import N, T, l, o, one
from ...engine import END, Loop, app, model

NAME, WHAT = "look_into", "Looks one question up and keeps only facts with a proof"
WHY = "The loop of 12-22 (up to 3 rounds), one place after the other"


def place(s):
    left = [p for p in dict.fromkeys(s.args.get("places") or ["web"]) if p not in s.d.setdefault("been", [])]
    if s.d.get("state") == "complete" or not left:
        return "enough", s.d.get("state") or "nowhere left to look"
    s.d["place"] = left[0]
    s.d["been"].append(left[0])
    return "look", places.SAID.get(left[0], left[0])


def look(s):
    """The whole find loop runs in here; its state is kept in ours, so a killed job goes on inside it."""
    here = s.d["place"]
    src = places.source(s.job, here)
    d = s.d.setdefault("find", {}).setdefault(here, {"wish": s.args["question"], "depth": s.args.get("depth") if s.args.get("depth") in find.SIZE else "quick", "rules": list(s.args.get("rules") or s.job.d["rules"])})
    ask = lambda q, shape, system="", think=False: s.job.asker(q, shape, system, think)   # noqa: E731
    if d.get("status") is None:
        old.run(find.loop(src), find.Find(d, src, ask=ask, stopped=s.job.stopped, say=s.job.say), lambda _d: s.job.save())
    s.d["trace_of"] = [f"{t['step']}: {t['out']}" for t in d["trace"]]
    have = {(f["at"], f["text"]) for f in s.tray["facts"]}
    mine = s.d.setdefault("facts", [])
    for f in d["facts"]:
        if (f["at"], f["text"]) in have:
            mine += [x["id"] for x in s.tray["facts"] if (x["at"], x["text"]) == (f["at"], f["text"])]
            continue
        number = max((x["id"] for x in s.tray["facts"]), default=0) + 1
        s.tray["facts"].append({**f, "id": number, "question": s.args["question"][:200], "place": here})
        mine.append(number)
    s.d["looked"] = [*s.d.get("looked", []), *(at for at, p in d["pages"].items() if p.get("ok"))][:30]
    s.d["searched"] = [*s.d.get("searched", []), *(w for q in d["questions"] for w in q["tried"])][:30]
    s.d["state"], s.d["open"] = d["status"], d["open"]
    return {"complete": "all of it", "partly": "a part", "nothing": "nothing"}[d["status"]], f"{len(d['facts'])} facts {places.SAID.get(here, here)}" + (f"; open: {'; '.join(d['open'])}"[:200] if d["open"] else "")


def premise(s):
    """Does the question rest on something that is not so?"""
    mine = [f for f in s.tray["facts"] if f["id"] in s.d.get("facts", [])]
    if not mine or not s.args.get("claims"):          # 12-23: asked about every question, it called "the latest version" a false belief
        return "fine", ""
    ids = {f["id"] for f in mine}

    def ok(got) -> str:
        return "name the facts that say so" if got.get("so") == "no" and not set(got.get("facts") or []) & ids else ""
    got = s.ask([f"The question: {s.args['question']}", f"The user takes for granted: {s.args['claims']}", "What was found:", *(f"{f['id']}. {f['text']}" for f in mine[:30]), "",
                 "- so: is what he takes for granted true? \"no\" only when a fact clearly says that it is not (he asks why X fails, and a fact says X works). Not said by any fact: \"yes\".",
                 "- believed: what he takes for granted, in his words. - is: how it really is. - facts: the numbers of the facts that say so."], o(so=one("yes", "no"), believed=T, facts=l(N, 4), **{"is": T}), ok=ok)
    if got.get("so") == "no":
        s.d["other"] = {"believed": got.get("believed") or "", "so": got.get("is") or "", "facts": [n for n in got.get("facts") or [] if n in ids]}
        return "not so", s.d["other"]["so"]
    return "fine", ""


def close(s):
    facts, state = s.d.get("facts") or [], s.d.get("state")
    open_ = list(s.d.get("open") or [])
    if s.d.get("cut"):
        open_.append(f"not finished: {s.d['cut']}")
    carries = {"facts": facts, "open": open_, "looked": s.d.get("looked", []), "searched": s.d.get("searched", [])}
    if s.d.get("other"):
        s.end("other", why=s.d["other"]["so"], **{**carries, **s.d["other"], "facts": facts})
    elif state == "complete":
        s.end("done", result=f"{len(facts)} facts", **carries)
    elif facts:
        s.end("partly", result=f"{len(facts)} facts", why="; ".join(open_)[:400] or "not everything was found", **carries)
    else:
        s.need("know", s.args["question"], why="; ".join(open_)[:400] or "nothing was found", **carries)
    for text in open_ if state != "complete" else []:
        if text not in s.tray["open"]:
            s.tray["open"].append(text)
    return "ok", s.out["is"]


def table() -> Loop:
    return Loop(NAME, "Look into", WHAT, "place", "close", 1, {
        "place": app("Where to look next?", place, {"look": "look", "enough": "premise"}, 4, "close"),
        "look": app("Searches, picks, reads, judges, and searches again with other words", look, {"all of it": "place", "a part": "place", "nothing": "place"}, 3, "premise", uses="The find loop: it has its own picture"),
        "premise": model("Does the question rest on something that is not so?", premise, {"fine": "close", "not so": "close"}, 1, "close"),
        "close": app("Hands on the facts, and what stayed open", close, {"ok": END}, 1, END),
    })
