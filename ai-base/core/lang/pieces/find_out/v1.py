"""FIND OUT: the user wants to know something, or what he should do. Those two are one piece: the only difference is the step CHOOSE.
args: question, about (web, files, code, this computer, another device, people and accounts), file"""
from __future__ import annotations

import re

from .... import kinds
from ... import places, tools
from ...ask import RAW, T, l, o, one
from ...engine import END, OUTCOMES, Loop, app, call, model

NAME, WHAT = "find_out", "Finds something out, or says what to do; changes nothing"
WHY = "Draft 3: one IF (compare / should I) makes the difference between an answer and a recommendation"
KINDS = {"fact": "one thing is asked: what, who, when, how much, is it so", "place": "where something is", "cause": "why something is as it is, or what is wrong", "how": "how to do something, or how it works",
         "sum": "it must be counted, added up or compared over the user's own files (how much did I spend, which are double, how many)", "compare": "which one is better, what is the best X", "should I": "what the user should do"}
CHOICE = ("compare", "should I")


def kind(s):
    about = s.args.get("about") or "web"
    got = s.ask([f"The user asks: {s.args['question']}", *(f"His rule: {r}" for r in s.job.d["rules"]), f"It is about: {about}", "",
                 "- kind: " + "; ".join(f"{k} = {v}" for k, v in KINDS.items()),
                 "- choose: only for compare and should I: what is to be chosen between, in a few words (\"a tool to edit PDFs\", \"SQLite or DuckDB\"); else \"\".", "- options: the names he gave himself to choose from; else [].",
                 "- questions: 1 to 4 questions that must be looked up to answer him, each complete and understandable alone, with the exact names. One is best when it is one plain question. For compare and should I: first what there is and what it can do.",
                 "- own: up to 2 things about his own computer or files that must be known first (which graphics card he has, how big his files are); where = this computer or files; [] when nothing of his own matters.",
                 "- claims: what he states as a fact and the question rests on, which could turn out not to be so (\"the report crashes with a tax column\"); a plain question claims nothing: \"\"."],
                o(kind=one(*KINDS), claims=T, choose=T, options=l(T, 6), questions=l(T, 4, 1), own=l(o(what=T, where=one("this computer", "files")), 2)), think=True)
    s.d["kind"] = got.get("kind") or ("compare" if re.search(r"\b(?:best|better|which one)\b", s.args["question"], re.I) else "should I" if re.search(r"\bshould (?:i|we)\b", s.args["question"], re.I) else "fact")
    s.d["claims"] = got.get("claims") or ""
    s.d["choose"], s.d["options"] = got.get("choose") or "", got.get("options") or []
    if s.d["kind"] in CHOICE and not s.d["choose"]:
        s.d["choose"] = s.args["question"]
    rows = [{"question": q["what"], "places": [places.of(q["where"])[0]]} for q in got.get("own") or [] if q.get("what") and places.of(q["where"])[0] != places.of(about)[0]]
    rows += [{"question": q, "places": places.of(about)} for q in got.get("questions") or [s.args["question"]] if len(q) > 5]
    s.d["todo"] = rows or [{"question": s.args["question"], "places": places.of(about)}]
    if s.d["kind"] == "sum" and about in ("files", "code"):
        return "count", s.d["kind"]
    return "look", f"{s.d['kind']}: {'; '.join(r['question'] for r in s.d['todo'])}"


def work_out(s):
    """Counting is for a program, not for a model that reads: it writes one that only reads and prints."""
    from ....workplan import moves
    if not s.job.root or not s.job.root.is_dir() or not s.job.box:
        return "can not", "no folder"
    files = moves.files(s.job.root)
    rows = [f"{p.relative_to(s.job.root).as_posix()} ({p.stat().st_size} bytes)" for p in files[:80]]
    want = set(re.findall(r"\w{4,}", s.args["question"].lower()))
    best = sorted(files, key=lambda p: -sum(w in f"{p.name} {' '.join(moves._read(p)[:3])}".lower() for w in want))[:5]
    heads = [f"--- {p.relative_to(s.job.root).as_posix()}\n" + "\n".join(x[:160] for x in moves._read(p)[:6]) for p in best]

    def ok(got) -> str:
        code = got.get("code") or ""
        try:
            compile(code, "count.py", "exec")
        except (SyntaxError, ValueError) as exc:
            return f"it is no valid Python: {exc}"
        acts, touched = kinds.look(f"python -c {code}", s.job.root)
        bad = set(acts) & {"delete", "send", "install", "packages", "admin", "registry", "stop", "power", "download"} or re.search(r"open\([^)]*[\"'][wax]b?\+?[\"']|write_text|write_bytes|unlink|rename|shutil", code)
        return "it may only read and print" if bad else "" if "print" in code else "it prints nothing"
    got = s.ask([f"The user asks: {s.args['question']}", f"The folder: {s.job.root}", *rows, "How the likely files begin:", *heads, *([f"Your last program did not work:\n{s.d['code'][:3000]}\n{s.d['said'][-1200:]}"] if s.d.get("said") else []), "",
                 "- code: a short Python program (standard library only) that works this out from the files and prints it in clear lines with words and figures, also what was left out and why. Started in that folder, paths relative to it. It only reads and prints."], o(code=RAW), think=True, ok=ok, tokens=6000)
    if not got.get("code"):
        return "can not", "no usable program came"
    s.d["code"] = got["code"]
    place = (s.job.path.parent if s.job.path else s.job.root) / f"{s.job.path.stem if s.job.path else 'count'}-count.py"
    place.write_text(got["code"], encoding="utf-8")
    return "written", got["code"][:100]


def count_call(s) -> dict:
    place = (s.job.path.parent if s.job.path else s.job.root) / f"{s.job.path.stem if s.job.path else 'count'}-count.py"
    return {"tool": "run_command", "inputs": {"command": f'python "{place}"', "cwd": str(s.job.root)}, "why": "count it"}


def counted(s, out) -> None:
    text = tools.bare(out.get("result") or "") if out["is"] == "done" else "\n".join(out.get("tried") or [out.get("why") or out.get("what") or ""])
    s.d["said"] = text or "it printed nothing"
    if out["is"] == "done" and text and text != "(done, no output)":
        number = max((x["id"] for x in s.tray["facts"]), default=0)
        for n, line in enumerate([x for x in text.splitlines() if x.strip()][:60], 1):
            s.tray["facts"].append({"id": number + n, "question": s.args["question"][:200], "text": line.strip()[:400], "quote": line.strip()[:300], "at": "counted in the files", "title": "", "date": "", "place": "files"})
        s.d["mine"] = [*s.d.get("mine", []), *(number + n for n in range(1, 1 + len([x for x in text.splitlines() if x.strip()][:60])))]


def next_question(s):
    s.d["n"] = s.d.get("n", -1) + 1
    if s.d["n"] < len(s.d.get("todo") or []):
        return "one more", s.d["todo"][s.d["n"]]["question"]
    s.d["i"] = 0
    return ("choose" if s.d["kind"] in CHOICE and s.d.get("mine") else "all looked up"), ""


def seen(s, out) -> None:
    s.d["mine"] = list(dict.fromkeys([*s.d.get("mine", []), *(out.get("facts") or [])]))
    for key in ("looked", "searched"):
        s.d[key] = [*s.d.get(key, []), *(out.get(key) or [])][:40]
    if out["is"] != "done":
        s.d["open"] = [*s.d.get("open", []), *(out.get("open") or [out.get("why") or out.get("what") or ""])]
    if out["is"] == "other":
        s.d["other"] = out
        s.tray["notes"].append(f"Not so: {out['believed']}. It is: {out['so']}")


def tell(s) -> dict:
    other = s.d.get("other")
    return {"wish": s.args["question"] + (f"\n(He takes for granted: {other['believed']}. That is not so: {other['so']}. Say that first.)" if other else ""), "kind": "write-up" if s.args.get("file") else "list" if re.search(r"\b(?:list|all the|every)\b", s.args["question"], re.I) else "answer",
            "file": s.args.get("file") or "", "facts": s.d.get("mine", []), "open": list(dict.fromkeys(x for x in s.d.get("open", []) if x)), "decision": s.d.get("decision"), "looked": s.d.get("looked"), "searched": s.d.get("searched")}


def close(s):
    t, open_ = s.d.get("told") or {}, [x for x in s.d.get("open", []) if x]
    text = t.get("text") or "It could not be finished" + (f": {s.d['cut']}" if s.d.get("cut") else ".")
    more = {"text": text, "facts": s.d.get("mine", []), "saved": t.get("saved") or "", "decision": s.d.get("decision")}
    if s.d.get("other"):
        s.end("other", why=s.d["other"]["so"], believed=s.d["other"]["believed"], so=s.d["other"]["so"], **more)
    elif t.get("is") == "done":
        s.end("partly" if open_ else "done", **({"why": "; ".join(open_)[:400]} if open_ else {}), result=text[:200], **more)
    else:
        s.end("impossible", why="; ".join(open_)[:400] or s.d.get("cut") or "nothing was found", **more)
    return "ok", s.out["is"]


def table() -> Loop:
    after = {o_: "next" for o_ in OUTCOMES}
    return Loop(NAME, "Find out", WHAT, "kind", "close", 6, {
        "kind": model("What kind of question is it, and what must be looked up for it?", kind, {"look": "next", "count": "work_out"}, 1, "next"),
        "work_out": model("Writes a small program that counts it and changes nothing", work_out, {"written": "count", "can not": "next"}, 3, "next"),
        "count": call("Runs it", "use_tool", count_call, {"done": "tell", "partly": "tell", "need": "work_out", "other": "work_out", "impossible": "work_out"}, 3, "next", take=counted),
        "next": app("Is there another question to look up?", next_question, {"one more": "look", "choose": "choose", "all looked up": "tell"}, 8, "tell"),
        "look": call("Looks it up", "look_into", lambda s: {**s.d["todo"][s.d["n"]], "claims": s.d.get("claims") or ""}, after, 7, "tell", take=seen),
        "choose": call("Picks one for this user (only when he asks which, or what he should do)", "choose", lambda s: {"thing": s.d["choose"], "wish": s.args["question"], "options": s.d["options"] if len(s.d["options"]) > 1 else [], "places": places.of(s.args.get("about"))[:1]},
                       {o_: "tell" for o_ in OUTCOMES}, 1, "tell", take=lambda s, out: s.d.update(decision=out.get("decision"), mine=list(dict.fromkeys([*s.d.get("mine", []), *(n for x in (out.get("decision") or {}).get("options") or [] for c in x["cells"] for n in c["facts"])])))),
        "tell": call("Tells it", "tell", tell, {o_: "close" for o_ in OUTCOMES}, 1, "close", take=lambda s, out: s.d.update(told=out)),
        "close": app("Notes how it ended", close, {"ok": END}, 1, END),
    })
