"""PLAN, as he designed it: one loop for everything. 1 what kind of job (one question). 2 the app brings the questions for that kind. 3 FIND OUT on each of them, an answer may open a new one. 4 what must be decided; money, taste, risk and privacy
are his choice. 5 the steps, each one thing; the app checks the list. 6 he sees the plan; what he says changes it. 7 the next step: small enough = done and ticked off, too big = this same piece for that step, 3 levels at most.
8 a step that failed: another way, leave it out, or ask him; what was learned changes the rest. 9 after the last: is everything there? 10 a report, made by the app from the record.
A small job takes the short road: kind, steps, work. The record (core/lang/planning.py) lies in job.d["plans"] and is saved after every step.
args: goal, kind ("" = ask), depth, show (True: he sees the plan before the work starts); from the plan above: known [lines], whole (the whole job)"""
from __future__ import annotations

import re
import time

from ... import deciding, finders, recipes, tools
from ... import planning as p
from ...ask import B, RAW, T, l, o, one
from ...engine import END, Loop, app, call, model
from ..get_right.v1 import before

NAME, WHAT = "plan", "Makes a plan, does it step by step, and mends it on the way"
WHY = "His own design: the app holds the plan and ticks it off; the model is asked one thing at a time"
FIXED_BY = "use_tool"                                 # for each call; for the plan itself "trouble" below: another way, find out first, in parts, leave it out, ask him
TRIES, SHOWN, RUNS = 3, 6, 160                        # of one step; how often he sees the plan; steps of one plan with all their tries
STOP = re.compile(r"^\W*(?:(?:no|please),?\s+)?(?:stop|cancel|abort|forget (?:it|about it)|never ?mind|leave it|quit|abbrechen|vergiss es)(?:\W+(?:it|that|this|all|everything|the plan|please|now|here|bitte|thanks))*\W*$", re.I)      # the whole message: "stop using python, take node" is a correction
YES = re.compile(r"^\W*(?:yes|yeah|yep|ok|okay|sure|go|go on|go ahead|do it|start|fine|good|looks good|perfect|that is right|that's right|right|correct|ja|passt|gut|los)(?: (?:please|then|go|do it|go ahead|start|thanks|that is right|that's right|bitte))*\W*$", re.I)
YOURS = re.compile(r"^\W*(?:yes|ok|okay|you (?:choose|decide|pick)|your choice|(?:i )?(?:don'?t|do not) (?:know|care|mind)|no idea|whatever|any|either|default|egal|ja)\W*$", re.I)
PLAN_ONLY = "only the plan"


def rec(s) -> dict:
    return s.job.d["plans"][s.d["plan"]]


def kind(s) -> dict:
    return p.KINDS[rec(s)["kind"]]


def now(s) -> dict:
    return rec(s)["steps"][s.d["now"] - 1]


def deep(s) -> bool:
    return p.deeper(s.job, rec(s))


def begin(s):
    a = s.args
    finders.ready(s.job)
    goal, k = str(a.get("goal") or s.job.d["wish"]).strip(), a.get("kind")
    s.d["plan"] = p.new(s.job, goal, k if k in p.KINDS else "everyday job", int(a.get("depth") or 0), a.get("known") or (), a.get("whole") or "")
    if not goal:
        return "nothing wanted", ""
    return ("known", k) if k in p.KINDS else ("not known", "")


def which_kind(s):
    r = rec(s)
    got = s.ask([*before(s), *p.goal_lines(r), *p.there(s.job, 40), "", "One question: what kind of job is this?", *(f"- {k}: {v['about']}" for k, v in p.KINDS.items()),
                 "ready: does one of the ready ways of the app fit the whole of it?", *(f"- {k}: {v}" for k, v in recipes.READY.items()), f"- {recipes.NONE}: it is something else, or a program is written or mended"], o(kind=one(*p.KINDS), ready=one(*recipes.READY, recipes.NONE)))
    r["kind"] = got.get("kind") or "everyday job"
    ready = got.get("ready")
    if ready in recipes.READY and (r["kind"] in ("everyday job", "large project") or ready in ("sort files", "many files", "install") and not of_a_program(s, r["goal"])):
        r["recipe"] = ready                           # 12-24: "take out the copies", "our firm is called X now" were called a small fix, and the ready way was thrown away: 5 of the 12 plans that went wrong
        r["kind"] = "everyday job" if r["kind"].startswith("small") else r["kind"]
    return "ok", r["kind"] + (f", {r['recipe']}" if r["recipe"] else "")


# ---------- 2 and 3: the questions, and what is found out ----------
PROGRAM = re.compile(r"\.(?:py|pyw|js|mjs|ts|ps1|psm1|bat|cmd|sh|html?|css|cs|java|cpp|c|h|go|rs|php|rb|lua|vue|jsx|tsx|sql)$", re.I)


def of_a_program(s, text: str) -> bool:
    """Does he speak of a program of his? Its file by name, or its parts."""
    return any(PROGRAM.search(n) for n in p.names(text)) or bool(re.search(r"\b(?:program|script|function|class|method|variable|the code|bug|tests?|command line)\b", text, re.I))


def no_code(s, rows: list[dict]) -> list[dict]:
    """A letter, a list, a line in a settings file is no program (12-24: to change a port in three files it wrote a program, and mended that for 20 minutes). The step gets the right kind of work, the rest of it stays."""
    for x in rows:
        named = p.names(x.get("what") or "")
        if x.get("how") == "code" and named and not any(PROGRAM.search(n) for n in named) and not of_a_program(s, x["what"]):
            there = [n for n in named if finders.named(s.job, n, True)]
            new = [n for n in into(x["what"]) if n not in there] or [n for n in named if n not in there and re.match(r"\s*(?:write|create|make)\b", x["what"], re.I)]
            x["how"] = "output" if new else "do"
        elif x.get("how") == "ask" and into(x.get("what") or "") and re.match(r"\s*(?:write|create|make|put|add)\b", x["what"], re.I):
            x["how"] = "output"                       # "create overview.txt with ...": nobody has to be asked for that
    return rows


def put(s, rows, opened: bool = False) -> int:
    """New questions, as long as this kind of job has room for them, and none twice."""
    r, n = rec(s), 0
    for row in rows:
        q = " ".join(str(row.get("q") or "").split())
        if len(q) < 5 or len(r["questions"]) >= kind(s)["questions"] or any(p.flat(q) == p.flat(x["q"]) for x in r["questions"]):
            continue
        r["questions"].append({"q": q, "answer": "", "from": "", "where": row.get("where") or "files", "each": bool(row.get("each")), "opened": opened})
        n += 1
    return n


def questions(s):
    r = rec(s)
    if r["recipe"]:
        put(s, [{"q": q.format(goal=r["goal"][:300]), "where": "web" if w == "files or web" and not p.shut(s.job, "web") else w.partition(" or ")[0]} for q, w in recipes.FIRST.get(r["recipe"], ())])
        return "short road", f"the ready way: {r['recipe']}"
    rows = p.LISTS.get(r["kind"])
    if not rows or r["depth"]:
        return "short road", "a job of this kind needs no questions first"
    open_ = [x for x in rows if not p.shut(s.job, x[1])]
    s.d["list"] = [list(x) for x in open_]
    return ("ask", f"{len(open_)} questions") if open_ else ("short road", "nothing can be looked up: " + p.shut(s.job, rows[0][1]))


def pick(s):
    """The app brings the questions; the model only leaves out what does not matter, and puts in the names."""
    r, rows = rec(s), s.d["list"]
    goal = r["goal"][:300]
    got = s.ask([*p.goal_lines(r), *p.there(s.job, 40), "", "Before this can be planned, some things are looked up. The app has these questions:", *(f"{i}. {q.format(goal='...')}" for i, (q, _w, _e) in enumerate(rows, 1)), "",
                 "One question: which of them matter here? Give each one with its number, written out: with the real names of the things instead of \"...\", so that it can be understood alone. Leave out what does not matter or is known already."],
                o(questions=l(o(n={"type": "integer"}, q={"type": "string", "maxLength": 250}), len(rows))))
    put(s, [{"q": x["q"] if len(x.get("q") or "") > 11 and "..." not in x["q"] else rows[x["n"] - 1][0].format(goal=goal), "where": rows[x["n"] - 1][1], "each": rows[x["n"] - 1][2]} for x in got.get("questions") or [] if 1 <= (x.get("n") or 0) <= len(rows)]
        if got else [{"q": q.format(goal=goal), "where": w, "each": e} for q, w, e in rows])
    return "ok", f"{len(r['questions'])} questions"


def next_question(s):
    r = rec(s)
    for i, q in enumerate(r["questions"]):
        if q["from"]:
            continue
        s.d["q"] = i
        if q["where"] == "him":
            said = s.ask_user(q["q"])
            if STOP.search(said):
                r["stopped"] = "you stopped it"
                return "stop", ""
            q["answer"], q["from"] = ("he does not know: take what is usual" if not said.strip() or YOURS.search(said) else said.strip()[:1500]), "him"
            continue
        why = p.shut(s.job, q["where"])
        if why:
            q["answer"], q["from"] = f"not looked up: {why}", "nobody"
            continue
        return "find out", q["q"]
    if r["recipe"] and not r["steps"]:
        return "all known, ready way", r["recipe"]
    return ("all known, decide" if kind(s)["large"] and not r["depth"] and not s.d.get("decided") else "all known"), f"{len(r['questions'])} questions"


def found(s, out) -> None:
    q = rec(s)["questions"][s.d["q"]]
    good = out["is"] == "done"
    q["answer"], q["from"] = (str(out.get("text") or out.get("result") or "")[:6000], q["where"]) if good else (f"could not be found out: {str(out.get('why') or out.get('what') or '')[:200]}", "nobody")


def opens(s):
    """Does this answer open a new question? Several ways were named: each of them is looked into."""
    r, q = rec(s), rec(s)["questions"][s.d["q"]]
    if q["from"] == "nobody" or q["opened"] or not kind(s)["large"] or len(r["questions"]) >= kind(s)["questions"]:
        return "no", ""
    head = [*p.goal_lines(r), "", f"This was looked up: {q['q']}", f"The answer:\n<<<\n{q['answer'][:5000]}\n>>>", ""]
    if q["each"]:
        got = s.ask([*head, "One question: which ways does this answer name that could be right for him? Their names, the best first, 4 at most. Each one is then looked into."], o(names=l({"type": "string", "maxLength": 80}, 4)))
        n = put(s, [{"q": f"{x}: what speaks for it and against it, what does it cost and need, for this: {r['goal'][:200]}?", "where": q["where"]} for x in got.get("names") or [] if x], True)
    else:
        got = s.ask([*head, "Questions that are there already:", *(f"- {x['q']}" for x in r["questions"]), "", "One question: does this answer open a new question that must be known before the steps can be planned? Only then name it, so that it can be understood alone; mostly there is none: []."],
                    o(new=l(o(q={"type": "string", "maxLength": 250}, where=one(*p.WHERE)), 2)))
        n = put(s, got.get("new") or [], True)
    return ("new ones" if n else "no"), f"{n} new questions"


# ---------- 4: what must be decided ----------
def decide(s):
    r = rec(s)
    s.d["decided"] = True
    got = s.ask([*p.goal_lines(r), *p.there(s.job, 40), "What was found out:", *(p.known(r, "", 12, 1500) or ["- nothing"]), "",
                 "One question: what has to be decided before the steps can be written, and what do you recommend?", "- decisions: only real choices between ways that lead to different work, the most important first. Not what he has said already.", "- options: 2 to 4 short ones. pick: one of them, word for word. why: the reason, one sentence.",
                 "- about: money, taste, risk or privacy when it is a matter of his money, his taste, a danger to his things or his private data: then he is asked. Else \"how it is built\".",
                 "- programs: the programs (by the name of their command) that your way needs; the app looks whether they are on this computer."],
                o(decisions=l(o(what={"type": "string", "maxLength": 200}, options=l({"type": "string", "maxLength": 120}, 4, 2), pick={"type": "string", "maxLength": 120}, why={"type": "string", "maxLength": 250}, about=one("how it is built", *p.HIS)), 6), programs=l({"type": "string", "maxLength": 40}, 6)), think=True)
    rows = [d for d in got.get("decisions") or [] if d.get("what") and (d.get("pick") or d.get("options"))]
    his = sorted((d for d in rows if d.get("about") in p.HIS), key=lambda d: p.HIS.index(d["about"]))[:3]
    r["decisions"] = [{"what": d["what"], "pick": d.get("pick") or d["options"][0], "why": d.get("why") or "", "by": "him?" if d in his else "model", "options": d.get("options") or []} for d in rows]
    r["programs"] = {x: bool(s.job.box and s.job.box.program(x)) for x in got.get("programs") or [] if re.fullmatch(r"[\w.+\-]{2,40}", x)}
    return "ok", "; ".join(f"{d['what']}: {d['pick']}" for d in r["decisions"])


def his_choice(s):
    r = rec(s)
    for i, d in enumerate(r["decisions"]):
        if d["by"] != "him?":
            continue
        others = [x for x in d["options"] if x != d["pick"]]
        said = s.ask_user("\n".join([d["what"], *([f"About your question: {d['told']}"] if d.get("told") else []), f"I would take: {d['pick']}" + (f", because {d['why']}" if d["why"] else ""), "What do you want?"]), [d["pick"], *others], d["pick"]).strip()
        if STOP.search(said):
            r["stopped"] = "you stopped it"
            return "stop", ""
        if said.endswith("?") and said not in d["options"] and not d.get("told"):
            s.d["his"] = {"i": i, "said": said}
            return "he asks something", said
        if said and not YOURS.search(said):
            d["pick"], d["why"] = said[:500], "he wants it so"
        d["by"] = "him"
    return "ok", ""


def explain(s):
    r = rec(s)
    d = r["decisions"][s.d["his"]["i"]]
    got = s.ask([*p.goal_lines(r), "What is known:", *p.known(r, d["what"], 6, 900), f"He has to decide: {d['what']} ({' / '.join(d['options'])})", f"He asks: {s.d['his']['said']}", "", "One question: what is the answer to him? One or two plain sentences; what is not known is said so."], o(answer=T))
    d["told"] = got.get("answer") or "I do not know that."
    return "ok", d["told"]


# ---------- 5: the steps ----------
def fill(s):
    """A ready way: only its blanks are asked for, the app makes the steps."""
    r = rec(s)
    if r["recipe"] in ("sort files", "many files") and not r.get("point") and s.job.box is not None:
        r["point"] = tools.checkpoint(s.job.box, f"before: {r['goal'][:60]}")
    rows = no_code(s, recipes.fill(s, r) or [])
    if not rows:
        r["recipe"], r["steps"] = "", []
        return "does not fit", "the steps are made freely"
    r["steps"] = p.first(rows, deep(s))
    for x, row in zip(r["steps"], rows):
        x.update({k: row[k] for k in ("ready", "from", "file", "check") if k in row})
    return "ok", f"{r['recipe']}: {len(rows)} steps"


def freely(x: dict) -> None:
    """The step is said anew: it is no longer the ready one."""
    for k in ("ready", "from", "file", "check"):
        x.pop(k, None)


def here(s, most: int = 6000) -> list[str]:
    r = rec(s)
    return [*(before(s) if not r["depth"] else []), *p.goal_lines(r), *p.there(s.job), *p.texts(s.job, p.his_words(r), most), "What is known:", *(p.known(r, r["goal"], 12, 900) or ["- nothing more"])]


def steps(s):
    r, k = rec(s), kind(s)
    r["recipe"] = ""                                  # here they are made freely
    may_ask = not s.d.get("asked_first") and len(r["questions"]) < k["questions"]
    s.d["asked_first"], d = True, deep(s)

    def ok(g) -> str:
        rows = p.tidy(g.get("steps") or [], r)
        s.d["last_rows"] = rows or s.d.get("last_rows") or []
        if not rows:
            return "" if may_ask and g.get("unknown") else "steps: at least one"
        return p.wrong(rows, r, finders.files(s.job))
    shape = {"steps": l(o(**p.step_form(d)), k["steps"])} | ({"unknown": l(o(q={"type": "string", "maxLength": 250}, where=one(*p.WHERE, "him")), 2)} if may_ask else {})
    got = s.ask([*here(s), "", f"One question: which steps lead there, in which order? As few as possible, {k['steps']} at most.", *p.STEP_TELL[:1], *p.how_tell(d), *p.STEP_TELL[1:],
                 "- No steps for looking at files that stand above, for checking, for reporting: the app does that. Nothing he did not ask for.", *(["- A program that is NOT on this computer and is needed: getting it is a step."] if r["programs"] else []),
                 *(["- unknown: only what must be known BEFORE the steps can be written at all; it is found out first and you are asked again. where \"him\" = only he can say it. Mostly []."] if may_ask else [])], o(**shape), ok=ok, think=k["large"])
    if may_ask and got.get("unknown") and not s.d.get("went_back"):
        s.d["went_back"] = True
        if put(s, got["unknown"]):
            return "first find out", "; ".join(x["q"] for x in got["unknown"] if x.get("q"))
    rows = p.tidy(got.get("steps") or [], r)
    if not rows:                                      # what was wrong with its list was only a part of it: the good steps stay
        for x in s.d.get("last_rows") or []:
            x = {**x, "needs": []}
            if p.wrong([*rows, x], r).lstrip("~") == "":
                rows.append(x)
    s.d.pop("last_rows", None)
    rows = no_code(s, [x for x in rows if x.get("what")]) or [{"what": r["goal"], "how": "code" if r["kind"] in ("small fix", "small feature") else "do"}]       # no usable answer: the job itself is the one step
    r["steps"] = p.first(rows, d)
    return "ok", f"{len(r['steps'])} steps"


# ---------- 6: he sees the plan ----------
def show(s):
    r = rec(s)
    if s.args.get("show") is False or r["depth"]:
        return "yes", "not shown"
    if s.args.get("show") == "big" and len(r["steps"]) <= 2 and not re.search(r"\bplan\b", s.args["goal"], re.I):
        return "yes", "too small to be shown first"      # what costs money or can not be undone asks by itself
    n = s.d.setdefault("version", 1)
    needs = deciding.sort(s.job, r)
    said = s.ask_user(p.plain(r, n, s.d.get("tell") or "", deciding.lines(needs)), ["yes", PLAN_ONLY, "stop"], "yes").strip()
    if YES.search(said):
        deciding.grant(needs)
        return "yes", ""
    if STOP.search(said):
        r["stopped"] = "you stopped it"
        return "stop", said
    if p.flat(said) == PLAN_ONLY:
        r["stopped"] = PLAN_ONLY
        return "stop", said
    s.d["said"], s.d["version"] = said, n + 1
    if r["recipe"] and not said.endswith("?") and p.words(said):
        r["said"].append(said[:1000])
        s.d["tell"] = ""
        return "other blanks", said
    return "something else", said


DULL = set("want need like that this with the and touch move delete change them all any more only yet now there here what".split())


def correct(s):
    """He said what is wrong: the named steps change, the rest stays as it is."""
    r, d, said = rec(s), deep(s), s.d["said"]
    if len(p.words(said)) == 0 and not re.search(r"\d", said):        # "no", "hm": nothing to work with
        s.d["tell"] = "What should be different? Say it in your own words."
        return "ok", "nothing said"

    def ok(g) -> str:
        rows = [c for c in g.get("changes") or [] if c.get("do") != "remove"]
        nums = {x["n"] for x in r["steps"]}
        lost = [c.get("n") for c in g.get("changes") or [] if c.get("do") != "add after" and c.get("n") not in nums]
        if lost:
            return f"there is no step {lost[0]}"
        if bad := p.wrong([c for c in rows if c.get("do") == "add after"], r, finders.files(s.job), True):
            return bad
        told = {c.get("n") for c in g.get("changes") or [] if c.get("do") != "add after"}
        for m in re.finditer(r"\b(?:not|instead of|rather than|nicht|statt)\s+(?:in |into |the |a |called )*[\"']?([\w-]{3,40})", said, re.I):      # "no, not old: archive": 12-24 the folder archive was added, and the folder old was made as well
            left_ = next((x for x in r["steps"] if x["n"] not in told and re.search(rf"(?<![\w-]){re.escape(m[1])}(?![\w-])", x["what"], re.I)), None)
            if left_ and m[1].lower() not in DULL:
                return f"~step {left_['n']} still says \"{m[1]}\", and he does not want that: change or remove it"
        return "" if g.get("changes") or g.get("answer") else "changes or an answer to him"
    got = s.ask([*here(s, 3000), "The plan he was shown:", *p.ticked(r), "", f"He says to it: \"\"\"{said[:2000]}\"\"\"", "", "One question: what does that change? The plan stays as it is except for this.",
                 "- changes: change step n (all its fields, new), remove step n, or add after step n (0 = at the start). A step he does not speak of is not touched. [] when he only asks something.", "- answer: when he asked something, the answer in one or two sentences, else \"\".", *p.how_tell(d), *p.STEP_TELL],
                {**p.changes_form(d), "properties": {**p.changes_form(d)["properties"], "answer": T}, "required": ["changes", "answer"]}, ok=ok)
    if not got:
        s.d["tell"] = "I did not get that. Say it in other words, please."
        return "ok", "no usable answer"
    n = p.change(r, got.get("changes") or [], d)
    if n or not said.endswith("?"):
        r["said"].append(said[:1000])
    s.d["tell"] = got.get("answer") or ("" if n else "Nothing in the plan changes with that. What should be different?")
    return ("ok" if r["steps"] else "nothing left"), f"{n} steps changed"


# ---------- 7: the next step ----------
def permits(s):
    """DECIDE: what is harmless goes on, for the rest he is asked once for all of it, what is never allowed is not begun. Also for every step that came in later."""
    r = rec(s)
    leave_out(r)
    needs = deciding.sort(s.job, r)
    for x, why in needs["never"]:
        x["state"], x["result"] = "failed", f"not allowed: {why}"
    may = {a for g in s.job.d.get("granted") or [] if g.get("depth", 0) < r["depth"] for a in g["acts"]}      # he said yes to this for the step that this small plan is made for
    needs["ask"] = [(x, why) for x, why in needs["ask"] if not {a for a in x["judged"]["ask"] if a != "spend"} <= may or x.update(yes=list(x["judged"]["ask"]))]
    if needs["ask"]:
        said = s.ask_user("\n".join(["I need your yes for:", *(f"- step {x['n']}, {x['what'][:300]}: {why}" for x, why in needs["ask"]), "May I?"]), ["yes", "no"], "yes").strip()
        if STOP.search(said):
            r["stopped"] = "you stopped it"
            return "stop", said
        only = {int(n) for n in re.findall(r"\b\d{1,2}\b", said)} if re.search(r"\b(?:only|just|nur)\b", said, re.I) else set()
        good = [(x, why) for x, why in needs["ask"] if YES.search(said) or x["n"] in only]
        deciding.grant({"ask": good})
        no = [x for x, _why in needs["ask"] if not any(x is g for g, _w in good)]
        for x in no:
            x["state"], x["result"] = "failed", "you said no" + (f": {said}" if len(said.split()) > 1 else "")
            r["no"].append(x["what"])
        if no:
            return "he said no", said
    return ("not allowed", needs["never"][0][1]) if needs["never"] else ("go on", "")


def leave_out(r: dict) -> None:
    left_out = {x["n"]: x for x in r["steps"] if x["state"] in ("failed", "skipped") and not x.get("not_needed")}
    for x in r["steps"]:
        if x["state"] == "open" and (gone := [n for n in x["needs"] if n in left_out]):
            x["state"], x["result"] = "skipped", f"it needs step {gone[0]} ({left_out[gone[0]]['what'][:80]})"
            left_out[x["n"]] = x


def next_step(s):
    r = rec(s)
    leave_out(r)
    x = next((x for x in r["steps"] if x["state"] == "open"), None)
    if not x:
        return "none left", ""
    sign = f"{x['tries']} {x['what']}"
    if "spend" in (x.get("judged") or {}).get("ask", ()) and x.get("allowed") != sign:       # a purchase is asked for now, with what and how much, and for every try anew
        if x.get("priced") != sign:
            s.d["now"] = x["n"]
            return "costs money", x["what"]
        said = s.ask_user(f"This costs money: {x['what']}\nWhat is bought: {x['buys']}\nMay I buy it?" + (f" (try {x['tries'] + 1})" if x["tries"] else ""), ["yes", "no"], "yes")
        if STOP.search(said):
            r["stopped"] = "you stopped it"
            return "stop", said
        if not YES.search(said):
            x["state"], x["result"] = "failed", "you said no" + (f": {said}" if len(said.split()) > 1 else "")
            r["no"].append(x["what"])
            return "he said no", said
        x["allowed"], x["bought"] = sign, x["buys"]
    if x["how"] == "output" and any(finders.named(s.job, n, True) == [n] for n in into(x["what"])):
        x["how"] = "do"                               # into a file that is there already: that is a change of a file, never a new text over it
    x["tries"] += 1
    s.d["now"], s.d["since"] = x["n"], time.time()
    if x["how"] == "plan" and not deep(s):
        x["how"] = "do"
    p.carry(s.job, r, x)
    deciding.open_(s.job, r, x)
    s.job.say(f"Step {x['n']} of {len(r['steps'])}: {x['what'][:140]}")
    return {"each@v1": "each", "later@v1": "clock"}.get((x.get("ready") or {}).get("piece"), x["how"]), f"{x['n']}. {x['what']}"


def price(s):
    """What exactly is bought, and for how much? A price that stands nowhere is not made up."""
    r, x = rec(s), now(s)
    lines = [*p.goal_lines(r), "What is known:", *(p.known(r, x["what"], 8, 1500) or ["- nothing more"]), *(f"- {f['text'][:600]}" for f in s.tray["facts"][-4:]), f"The next step costs money: {x['what']}"]
    have = "\n".join(lines)
    got = s.ask([*lines, "", "One question: what exactly is bought, and for how much? thing: with its name and number. price: only when it stands above, else \"\"."], o(thing={"type": "string", "maxLength": 160}, price={"type": "string", "maxLength": 60}),
                ok=lambda g: "price: that figure stands nowhere above" if any(n not in have for n in re.findall(r"\d+", g.get("price") or "")) else "")
    x["buys"] = f"{got.get('thing') or x['what']}, {got.get('price') or 'I do not know the price'}"
    x["priced"] = f"{x['tries']} {x['what']}"
    return "ok", x["buys"]


def code_kind(s) -> str:
    r, x = rec(s), now(s)
    fixed = {"small fix": "fix", "small feature": "feature"}.get(r["kind"])
    any_ = any(n.endswith((".py", ".js", ".ts", ".ps1", ".html", ".css", ".cs", ".java", ".cpp", ".c", ".go", ".rs", ".php", ".bat", ".sh")) for n in finders.files(s.job))
    return fixed if fixed and any_ else "fix" if re.search(r"\b(?:fix|repair|mend|correct)\b", x["what"], re.I) else "feature" if any_ and re.search(r"\b(?:add|change|extend|adapt)\b", x["what"], re.I) else "make"


def code_args(s) -> dict:
    r, x = rec(s), now(s)
    his = f"\nHis own words: {r['goal'][:2000]}" if p.flat(r["goal"]) != p.flat(x["what"]) else ""
    return {"goal": x["what"] + his + "".join(f"\nHe said then: {t[:500]}" for t in r["said"][-3:]), "kind": code_kind(s), "check": ""}


def plan_args(s) -> dict:
    r, x = rec(s), now(s)
    return {"goal": x["what"], "kind": "small feature" if r["kind"] in ("small fix", "small feature", "large program") else "everyday job", "depth": r["depth"] + 1, "show": False, "whole": r["whole"] or r["goal"], "known": s.job.d.get("plan_notes", [])[1:]}


PLACES = {"files": "files", "pc": "this computer", "web": "web"}


def find_args(s) -> dict:
    x = now(s)
    return {"question": x["what"], **({"places": want} if (want := [a for a, b in PLACES.items() if not p.shut(s.job, b)]) and len(want) < 2 else {})}


def into(what: str) -> list[str]:
    """The file a text is to be written into: "a summary of notes.txt into summary.md" = summary.md."""
    return [n for n in p.names(what) if re.search(r"\b(?:in|into|to|as|called|named)\s+(?:(?:a|the) )?(?:new )?(?:file )?(?:called |named )?[\"'`]?(?:\./)?" + re.escape(n), what, re.I)]


def file_of(x: dict) -> str:
    return x["file"] if "file" in x else next(iter(into(x["what"])), "")


def out_args(s) -> dict:
    x = now(s)
    if x["how"] == "ask":
        return {"text": x["what"], "to": "question", "question": x["what"], "choices": []}
    file = file_of(x)
    return {"text": s.d.get("text") or "", "to": "file" if s.d.get("file") else "chat", "file": file if s.d.get("file") else ""}


def write(s):
    """The text he gets. Only out of what is known."""
    r, x = rec(s), now(s)
    file, check = file_of(x), x.get("check")
    s.d["file"] = bool(file)
    lines = [*p.goal_lines(r), *p.there(s.job), *(p.texts(s.job, "", 24000, x["from"], 12) if x.get("from") else p.texts(s.job, x["what"], 9000)), "What is known:", *(p.known(r, x["what"], 10, 3000) or ["- nothing more"]), "", f"Now: {x['what']}",
             "One question: what is the text? Only what is known above, nothing made up; plain words, not longer than needed; the text itself without a word about it.", *(["It is a table for a file: the first line names the columns, then one line for each, cells with ; between them."] if (check or {}).get("table") else [])]
    have = "\n".join(lines)
    got = s.ask(lines, o(text=RAW), tokens=3000, ok=(lambda g: recipes.flaws(s.job, g.get("text") or "", check, have) if (g.get("text") or "").strip() else "the text is empty") if check else None)
    s.d["text"] = got.get("text") or ""
    return ("ok" if s.d["text"].strip() else "no text"), s.d["text"][:150]


def no_text(s):
    x = now(s)
    s.d["came"] = "failed"
    x["last"] = "no text came"
    return "ok", ""


RESULT = {"use_tool@v2": "result", "find_out@v5": "text", "code@v1": "result", "plan@v1": "text", "output@v1": "said", "each@v1": "text", "later@v1": "text"}


def took(piece: str):
    """What a step brought goes into the record, with what really ran: a saved workflow is built from that."""
    def take(s, out) -> None:
        x, r, sub = now(s), rec(s), s.d["subs"][f"{s.d['at']}.{s.d['visits'][s.d['at']]}"]
        text = str(out.get(RESULT[piece]) or out.get("result") or out.get("text") or "")
        if out["is"] in ("done", "partly"):
            real = {"tool": out.get("tool"), "inputs": out.get("inputs"), "why": x["what"]} if piece == "use_tool@v2" else sub["args"]
            if piece == "plan@v1":
                x["plan"] = sub.get("plan")           # its own record: its number in job.d["plans"]
            if piece == "each@v1":
                x["made"] += out.get("made") or []    # the calls that worked: a workflow makes "each file" out of them again
            else:
                x["made"].append({"piece": piece, "args": real, "out": {k: (str(v)[:2000] if isinstance(v, str) else v) for k, v in out.items() if k != "plan" and (isinstance(v, (str, int, float, bool)) or k in ("files", "facts"))}})
            x["result"] = (text if x["how"] != "output" or not s.d.get("text") else s.d["text"] if not s.d.get("file") else f"written: {out.get('saved') or ''}")[:6000]
        if piece == "each@v1" and out["is"] == "partly" and not out.get("said_no"):       # FIX IT was there already: what did not work is named, the rest goes on
            x["part"], s.d["came"] = str(out.get("why") or "")[:400], "done"
            r["parts"].append(x["part"])
            return
        if out["is"] == "done":
            s.d["came"] = "done"
            if x["how"] == "ask":
                said = str(out.get("said") or text)
                x["result"] = said[:2000]
                r["questions"].append({"q": x["what"], "answer": said[:2000], "from": "him", "where": "him", "each": False, "opened": True})
            return
        x["last"] = str(out.get("why") or out.get("what") or "it did not work")[:900] + "".join(f"\n{str(t)[-250:]}" for t in (out.get("tried") or [])[-1:])
        s.d["came"] = "he said no" if out.get("said_no") else "his" if out["is"] == "need" and out.get("kind") in ("user", "choice") else "failed"
        if out["is"] == "partly":
            x["last"] = f"only a part is done: {x['last']}"
    return take


def after(s):
    """It came back. Is it done? What the app can see for itself nobody is asked."""
    r, x, came = rec(s), now(s), s.d.pop("came", "failed")
    deciding.close(s.job, r)
    if came == "he said no":
        x["state"], x["result"] = "failed", x.get("last") or "you said no"
        r["no"].append(x["what"])
        return "learned", "he said no"
    if came != "done":
        return ("only he can" if came == "his" else "failed"), x.get("last", "")
    rest = [y for y in r["steps"] if y["state"] == "open" and y is not x]
    if x["how"] == "do" and rest and not x.get("ready"):
        said = p.names(x["seen_by"])
        real = {n: finders.named(s.job, n, True) for n in said}
        fresh = [n for v in real.values() for n in v[:1] if (s.job.root / n).stat().st_mtime >= s.d["since"] - .1]
        if not (said and all(real.values()) and fresh):
            return "look", ", ".join(f"{n}: {'there' if v else 'not there'}" for n, v in real.items())
    x["state"] = "done"
    if x["how"] in ("find out", "ask", "plan") and rest and (kind(s)["large"] or x["how"] == "ask"):
        return "learned", ""
    return "done", ""


def seen(s):
    x = now(s)
    named = [f"- {n}: {'is there' if finders.named(s.job, n, True) else 'is not there'}" for n in p.names(x["seen_by"])]
    got = s.ask([f"A step of a job: {x['what']}", f"It is done when: {x['seen_by'] or 'what it says is so'}", f"It ran without an error. What came out: {x['result'][:1500] or '(nothing was said)'}", *(["The app looked:", *named] if named else []), *p.texts(s.job, f"{x['what']} {x['seen_by']}", 3000), *p.there(s.job), "",
                 "One question: is this step done, all of it? missing: only what is plainly not done, else \"\"."], o(done=B, missing={"type": "string", "maxLength": 300}))
    if got and got.get("done") is False and got.get("missing"):
        x["last"], x["doubts"] = f"it ran, but this is missing: {got['missing']}", x.get("doubts", 0) + 1
        if x["doubts"] < 2:                           # it ran twice: whether the whole is right is asked at the end, he is not troubled with a doubt
            return "no", x["last"]
    x["state"] = "done"
    return "yes", ""


# ---------- 8: a step that failed ----------
def trouble(s):
    r, x, d = rec(s), now(s), deep(s)
    if not s.d.pop("same_failure", False):            # his idea came: it is still the failure from before
        x["tried"].append({"what": x["what"], "how": x["how"], "said": x.get("last", "")[:400]})
    waits = p.waits_for(r, x["n"])
    if x["tries"] >= TRIES + 2 * bool(x.get("idea")):
        return "ask him", f"{x['tries']} tries"
    ways = {"other way": "the same thing reached in another way: what = the step said anew", **({"find out": "something must be known first: what = the question"} if len(r["steps"]) < 40 else {}), **({"in parts": "it is too big for one action: it gets a plan of its own"} if d and x["how"] != "plan" else {}),
            **({} if waits else {"leave out": "he gets what he wants without it"}), "ask him": "only he can help: what = what he must be asked"}
    before_ = {p.flat(t["what"]) for t in x["tried"]}

    def ok(g) -> str:
        if g.get("way") in ("other way", "find out"):
            if not g.get("what"):
                return "what exactly?"
            if p.flat(g["what"]) in before_ and g.get("how") == x["how"]:
                return "that was tried already: another way"
            return p.wrong([{**x, "what": g["what"], "how": "find out" if g["way"] == "find out" else g.get("how"), "needs": []}], {**r, "steps": []}, finders.files(s.job))
        return ""
    got = s.ask([*p.goal_lines(r), "The plan:", *p.ticked(r, x["n"], 150), "What is known:", *(p.known(r, f"{x['what']} {x.get('last', '')}", 6, 700) or ["- nothing more"]), "", f"Step {x['n']} did not work: {x['what']}", f"What it said: {x.get('last', '')[:900]}",
                 *(["Tried before:", *(f"- {t['what'][:200]}: {t['said'][:200]}" for t in x["tried"][:-1])] if len(x["tried"]) > 1 else []), *([f"He says about it: {x['idea']}"] if x.get("idea") else []), *p.texts(s.job, x["what"], 3000), *p.there(s.job),
                 *(["Good questions in such a case:", *(f"- {q}" for q in p.IF_TROUBLE[r["kind"]])] if r["kind"] in p.IF_TROUBLE and x["tries"] < 2 else []), *([recipes.HELPS[r["recipe"]]] if r["recipe"] else []), "", "One question: what now?", *(f"- {k}: {v}" for k, v in ways.items()), *p.how_tell(False)],
                o(way=one(*ways), what={"type": "string", "maxLength": 400}, how=one(*(h for h in p.HOWS if h != "plan")), seen_by={"type": "string", "maxLength": 200}, why={"type": "string", "maxLength": 200}), ok=ok, think=x["tries"] > 1)
    way = got.get("way")
    if way == "other way":
        freely(x)
        x.update(what=got["what"], how=got.get("how") or x["how"], seen_by=got.get("seen_by") or x["seen_by"], changed=True)
        return "again", got["what"]
    if way == "find out":
        p.change(r, [{"do": "add after", "n": x["n"] - 1, "what": got["what"], "how": "find out", "needs": []}], d)
        return "again", f"first: {got['what']}"
    if way == "in parts":
        freely(x)
        x["how"], x["changed"] = "plan", True
        return "again", "it gets a plan of its own"
    if way == "leave out":
        x["state"], x["result"], x["not_needed"] = "skipped", got.get("why") or x.get("last", ""), True
        return "left out", x["result"]
    x["ask"] = got.get("what") if way == "ask him" else ""
    return "ask him", x["ask"] or "no usable answer"


def ask_him(s):
    r, x = rec(s), now(s)
    his = s.d.get("only_he")
    if x["asked"] >= 2 or r["depth"] and not his:     # a plan inside a plan: the one above decides
        x["state"], x["result"] = "failed", x.get("last", "")
        return "give up", x["result"][:200]
    tried = [f"- {kept}" for t in x["tried"] if (kept := p.kept(t["what"], 160))]
    text = "\n".join([f"I can not go on alone with this step: {x['what']}", *([x["ask"]] if x.get("ask") else []), f"It says: {p.kept(x.get('last', ''), 400)}", *(["I tried:", *tried[-5:]] if len(tried) > 1 else []),
                      "What should I do? Tell me an idea, or \"go on\" when you have put it right, \"leave it out\", or \"stop\".", *([f"(I ask this the {x['asked'] + 1}nd time.)"] if x["asked"] else [])])
    said = s.ask_user(text, ["go on", "leave it out", "stop"], "leave it out").strip()
    x["asked"] += 1
    if re.match(r"^\W*leave (?:it|that|this) out|^\W*skip|^\W*no\W*$|^\W*without it", said, re.I):
        x["state"], x["result"] = "skipped", "you said: leave it out"
        return "leave it out", said
    if STOP.search(said):
        r["stopped"], x["state"], x["result"] = "you stopped it", "failed", x.get("last", "")
        return "stop", said
    if re.match(r"^\W*(?:go on|done|ok|yes|ready|try again|again)\W*$", said, re.I):
        x["tries"] = min(x["tries"], TRIES - 1)
        return "again", said
    x["idea"], x["tries"], s.d["same_failure"] = said[:1000], min(x["tries"], TRIES), True
    return "his idea", said


def only_he(s):
    s.d["only_he"] = True
    return "ok", ""


def rest(s):
    """What was learned changes the rest of the plan, and only what it must."""
    r, d = rec(s), deep(s)
    s.d.pop("only_he", None)
    open_ = [x for x in r["steps"] if x["state"] == "open"]
    if not open_ or len(r["steps"]) >= 40:
        return "ok", "nothing left to change"
    mine = {x["n"] for x in open_}

    def ok(g) -> str:
        for c in g.get("changes") or []:
            if c.get("do") != "add after" and c.get("n") not in mine:
                return f"step {c.get('n')} is not open: only {', '.join(map(str, sorted(mine)))} can change"
        return p.wrong([c for c in g.get("changes") or [] if c.get("do") == "add after"], r, finders.files(s.job), True)
    got = s.ask([*p.goal_lines(r), "The plan:", *p.ticked(r, 0, 500), "What is known:", *(p.known(r, " ".join(x["what"] for x in open_), 6, 700) or ["- nothing more"]), *p.there(s.job), "",
                 "One question: do the open steps still fit to what came out? Change only what must be changed; mostly nothing: [].", "- changes: change step n (all its fields, new; also when names or values are known now that the step needs), remove step n, or add after step n.", *p.how_tell(d), *p.STEP_TELL], p.changes_form(d), ok=ok)
    n = p.change(r, got.get("changes") or [], d)
    return "ok", f"{n} steps changed"


# ---------- 9 and 10 ----------
def proof(s):
    """A ready way knows what must be so at the end: the app looks itself."""
    r = rec(s)
    s.d["saw"], enough = recipes.look(s.job, r) if r["recipe"] and not r["depth"] else ([], False)
    if any(x.startswith("lost") for x in s.d["saw"]) and r.get("point"):
        try:
            s.job.box.execute("undo", {"op": "back", "name": r["point"]})
            back = "everything was put back as it was"
        except Exception as exc:
            back = f"it could not be put back by itself ({str(exc)[:100]}): say undo"
        for x in r["steps"]:
            if x["state"] == "done":
                x["state"], x["result"] = "failed", f"{s.d['saw'][0]}; {back}"
        return "all seen", s.d["saw"][0]
    whole = all(x["state"] == "done" for x in r["steps"])
    if enough and not s.d["saw"] and whole:
        r["complete"] = not r["parts"]
        return "all seen", "the app looked: everything is there"
    return "ask", "; ".join(s.d["saw"][:4])


def more(s):
    r, k, d = rec(s), kind(s), deep(s)
    if r["depth"]:
        return "all there", "the plan above looks at the whole"
    s.d["looked"] = s.d.get("looked", 0) + 1
    last, room = s.d["looked"] > k["more"] or p.used(s.job) >= p.ALL_STEPS, 5000
    made = list(dict.fromkeys(n for x in r["steps"] for m in x["made"] for a in [m["args"].get("inputs") or {}, {"path": " ".join(map(str, m["out"].get("files") or []))}] for w in str(a.get("path") or "").split() for n in finders.named(s.job, w)[:1]))

    def ok(g) -> str:
        if g.get("all_there") and s.d.get("saw"):
            return f"the app looked itself: {'; '.join(s.d['saw'][:4])}. Which steps put that right?"
        if g.get("all_there") is False and not g.get("missing"):
            return "missing: which steps are still needed?"
        return p.wrong(g.get("missing") or [], r, finders.files(s.job), True) if not g.get("all_there") else ""
    got = s.ask([*p.goal_lines(r), "What was done:", *p.ticked(r, 0, 700), *p.there(s.job), *p.texts(s.job, "", room, made[:4]), *(["The app looked itself, and this is not right yet:", *(f"- {x}" for x in s.d["saw"])] if s.d.get("saw") else []), "", "One question: is everything there now that he asked for?", "- all_there: true when each thing he named is there. Improvements, extras and checks he did not ask for are not missing. The report to him is made by the app.",
                 "- missing: else the steps that are still needed. What did not work above is not given again in the same way.", *p.how_tell(d), *p.STEP_TELL], o(all_there=B, missing=l(o(**p.step_form(d)), 6)), ok=ok, think=k["large"])
    if not got or got.get("all_there") is not False or not got.get("missing"):
        r["complete"] = True if got.get("all_there") else None
        r["missing"] = list(s.d.get("saw") or [])
        if r["missing"]:
            r["complete"] = False
            return "no more rounds", "; ".join(r["missing"])
        return "all there", ""
    r["complete"], r["missing"] = False, [x["what"] for x in got["missing"] if x.get("what")]
    if last:
        return "no more rounds", "; ".join(r["missing"])
    p.add(r, [x for x in got["missing"] if x.get("what")], d)
    r["missing"] = []
    return "more steps", f"{len(got['missing'])} more"


def close(s):
    if "plan" not in s.d or s.d["plan"] >= len(s.job.d.get("plans") or []):
        s.end("impossible", why=s.d.get("cut") or "there is nothing to plan")
        return "ok", ""
    r = rec(s)
    if s.d.pop("came", "") == "done" and now(s)["state"] == "open":       # the time was over just when it came back
        now(s)["state"] = "done"
    deciding.close(s.job, r)
    for old in s.job.d.pop("plan_notes", []):
        if old in s.job.tray["notes"]:
            s.job.tray["notes"].remove(old)
    state = {k: [x for x in r["steps"] if x["state"] == k] for k in ("done", "open", "failed", "skipped")}
    if r.get("stopped") == PLAN_ONLY:
        text = p.plain(r, s.d.get("version", 1)).rsplit("\n\n", 1)[0]
        s.end("done", text=text, result="the plan", plan=r)
        return "ok", "only the plan"
    lost = [x for x in state["skipped"] if not x.get("not_needed")]
    why = r.get("stopped") or s.d.get("cut") or "; ".join(r["parts"]) or (f"{state['failed'][0]['what'][:150]}: {' '.join(state['failed'][0]['result'].split())[:200]}" if state["failed"] else f"it is not complete: {r['missing'][0][:200]}" if r["missing"] else "not every step was done" if state["open"] or lost else "")
    if not why and not r["steps"] or state["open"] and "now" not in s.d and not (r.get("stopped") or s.d.get("cut")):
        why = "we did not come to a plan that you wanted" if s.d.get("version", 1) > 1 else "no plan was made"
    cut = r.get("stopped") or s.d.get("cut") or ("I could not get to an end with it" if state["open"] and r["steps"] and s.d.get("now") else "")
    text = p.report(r, cut)
    if state["done"] and not why:
        s.end("done", text=text, result=text[:200], plan=r)
    elif state["done"]:
        s.end("partly", text=text, why=why, plan=r)
    else:
        no = bool(r.get("stopped") or r["no"])
        s.end("impossible", why=why or "nothing could be done", text=text, said_no=no, plan=r)
    return "ok", s.out["is"]


def table() -> Loop:
    five = lambda to: {k: to for k in ("done", "partly", "need", "other", "impossible")}   # noqa: E731
    find_first = lambda s: {"question": rec(s)["questions"][s.d["q"]]["q"], "about": rec(s)["questions"][s.d["q"]]["where"]}   # noqa: E731
    do = lambda s: {**({"tool": ""} if not now(s).get("ready") else now(s)["ready"]["args"]), "why": now(s)["what"], "tries": 3, "ask": False}   # noqa: E731
    asks = 30
    return Loop(NAME, "Plan", WHAT, "begin", "close", 1, {
        "begin": app("Open the record of the plan", begin, {"known": "questions", "not known": "kind", "nothing wanted": "close"}, 1, "close"),
        "kind": model("What kind of job is this?", which_kind, {"ok": "questions"}, 1, "questions"),
        "questions": app("Which questions belong to this kind of job?", questions, {"ask": "pick", "short road": "next_question"}, 1, "next_question"),
        "pick": model("Which of these questions matter here?", pick, {"ok": "next_question"}, 1, "next_question"),
        "next_question": app("The next question that is still open", next_question, {"find out": "find", "all known": "steps", "all known, decide": "decide", "all known, ready way": "fill", "stop": "close"}, asks, "steps"),
        "find": call("Find it out", "find_out@v5", find_first, five("opens"), asks, "steps", take=found),
        "opens": model("Does the answer open a new question?", opens, {"new ones": "next_question", "no": "next_question"}, asks, "steps"),
        "decide": model("What has to be decided?", decide, {"ok": "his_choice"}, 1, "steps"),
        "his_choice": app("What is his choice, he is asked", his_choice, {"ok": "steps", "he asks something": "explain", "stop": "close"}, 8, "steps"),
        "explain": model("He asks something about it", explain, {"ok": "his_choice"}, 6, "steps"),
        "steps": model("Which steps lead there?", steps, {"ok": "show", "first find out": "next_question"}, 3, "close"),
        "fill": model("What goes into the blanks of the ready way?", fill, {"ok": "show", "does not fit": "steps"}, SHOWN, "steps"),
        "show": app("He sees the plan", show, {"yes": "permits", "something else": "correct", "other blanks": "fill", "stop": "close"}, SHOWN, "close"),
        "correct": model("What does he want different?", correct, {"ok": "show", "nothing left": "steps"}, SHOWN, "close"),
        "permits": app("DECIDE: which steps go on by themselves, for which is he asked?", permits, {"go on": "next", "he said no": "rest", "not allowed": "rest", "stop": "close"}, RUNS, "close", uses="Your settings on the Tools page"),
        "price": model("What is bought, and for how much?", price, {"ok": "next"}, RUNS, "close"),
        "next": app("The next step that is not done", next_step, {"do": "do", "code": "code", "find out": "look_up", "plan": "deeper", "ask": "output", "output": "write", "each": "each", "clock": "clock", "costs money": "price", "none left": "proof", "he said no": "rest", "stop": "close"}, RUNS, "close"),
        "do": call("Do this one step", "use_tool@v2", do, five("after"), RUNS, "close", take=took("use_tool@v2")),
        "each": call("The same with every file", "each@v1", lambda s: now(s)["ready"]["args"], five("after"), RUNS, "close", take=took("each@v1")),
        "clock": call("Put it on the clock", "later@v1", lambda s: now(s)["ready"]["args"], five("after"), RUNS, "close", take=took("later@v1")),
        "code": call("Do this step in the program", "code@v1", code_args, five("after"), RUNS, "close", take=took("code@v1")),
        "look_up": call("Find out what this step needs", "find_out@v5", find_args, five("after"), RUNS, "close", take=took("find_out@v5")),
        "deeper": call("This step gets a plan of its own", "plan@v1", plan_args, five("after"), RUNS, "close", take=took("plan@v1")),
        "write": model("Write the text he gets", write, {"ok": "output", "no text": "no_text"}, RUNS, "close"),
        "no_text": app("There is no text", no_text, {"ok": "after"}, RUNS, "close"),
        "output": call("Give it to him, or ask him", "output@v1", out_args, five("after"), RUNS, "close", take=took("output@v1")),
        "after": app("Tick it off, or see what went wrong", after, {"done": "permits", "look": "seen", "learned": "rest", "failed": "trouble", "only he can": "only_he"}, RUNS, "close"),
        "seen": model("Is this step done?", seen, {"yes": "permits", "no": "trouble"}, RUNS, "permits"),
        "trouble": model("It did not work. What now?", trouble, {"again": "permits", "left out": "rest", "ask him": "ask_him"}, RUNS, "close"),
        "only_he": app("Only he can do this", only_he, {"ok": "ask_him"}, RUNS, "close"),
        "ask_him": app("He is asked", ask_him, {"again": "permits", "his idea": "trouble", "leave it out": "rest", "give up": "rest", "stop": "close"}, RUNS, "close"),
        "rest": model("Does the rest of the plan still fit?", rest, {"ok": "permits"}, RUNS, "permits"),
        "proof": app("What can the app see by itself?", proof, {"all seen": "close", "ask": "more"}, 5, "more"),
        "more": model("Is everything there that he asked for?", more, {"all there": "close", "more steps": "permits", "no more rounds": "close"}, 5, "close"),
        "close": app("The report, made from the record", close, {"ok": END}, 1, END),
    })
