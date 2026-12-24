"""CODE: one coding task as one loop. The app holds the steps, runs everything and puts every change in; the model answers one question at a time.
1 the app looks at the project: files, functions, how it is started, which tests pass now. 2 where can it be? the app offers the places, the model picks. 3 how does one see it? a check, and the app sees it fail first.
4 one change, old lines -> new lines; the app puts it in and refuses what would break the file or lose something. 5 the check, then the tests that passed before. Not right = taken off again, and the model is told what was tried and what came out.
6 six changes at most, twice the same = other places. 7 right: the check becomes a test of the project, then it is saved. The project is touched only by what is proved: until then it stays as it was, also when the job is killed.
args: goal, kind "fix" | "feature" | "make" | "", check (a command that shows it, or ""), helpers (False = without the extra tools: names of files and whole files only)"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ... import checkform, checks, codeput, codetests, codeview, codework, signs
from ...ask import RAW, N, T, either, l, o, one
from ...engine import END, Loop, app, call, model

NAME, WHAT = "code", "Mends a program, adds something small to it, or writes a new small one, until a check says it is right"
WHY = "His loop of 12-24: see it fail, find the place, one change, look again. get_right v1 let the model choose each move, and files lay half changed in between"
CHANGES, MORE, PLACES = 6, 2, 14                      # changes; for something that was forgotten; places offered
KINDS = {"fix": "something is there and does not do what it should", "feature": "something is to be added or done in another way", "make": "a new program that is not there yet"}
FAULT = re.compile(r"\b(?:fix|bug|error|crash\w*|broken|wrong|fails?|failing|doesn'?t|does not|not work\w*|traceback|exception|instead of|should (?:be|have)|kaputt|fehler|geht nicht|falsch)\b", re.I)
LOCKED = re.compile(r"^(?:the settings do not allow this check|you did not want this check)")
HOW = {"replace lines": "file; old = the lines that go, copied exactly as they stand above, only as many as needed; new = the lines that come in their place", "add a function": "file; text = a whole new function or class (a method: into = its class, else \"\"); the app finds the place",
       "new file": "path; text = the whole file"}


# ---------- 1 the project ----------
def begin(s):
    a, d = s.args, s.d
    d.setdefault("was", {})
    d.update(now={}, good=None, may=[], granted=[], tries=[], places=[], notes=[], said="", key="", same=0, keep=[], added=[], helpers=a.get("helpers") is not False, kind=a.get("kind") if a.get("kind") in KINDS else "", budget=CHANGES)
    if not str(a.get("goal") or "").strip():
        s.need("know", "what is to be done to the program")
        return "no", "no goal"
    if not s.job.root or not Path(s.job.root).is_dir():
        s.need("know", "in which folder the program is")
        return "no", "no folder"
    if not d["kind"]:
        code = [n for n in codeview.code_files(s) if Path(n).suffix.lower() in codeview.index.CODE]
        d["kind"] = "make" if not code else "fix" if FAULT.search(a["goal"]) else ""
    return ("ok" if d["kind"] else "which kind"), d["kind"]


def kind(s):
    got = s.ask([*wish(s), *codeview.listing(s, 40), "", "One question: what is this?", *(f"- {k}: {v}" for k, v in KINDS.items())], o(kind=one(*KINDS)))
    s.d["kind"] = got.get("kind") or "feature"
    return "ok", s.d["kind"]


def wish(s) -> list[str]:
    a, whole = s.args["goal"], str(s.job.d.get("wish") or "")
    return [f"The job: {a}", *([f"(It is a part of what he asked for: {whole[:600]})"] if whole.strip() and whole.strip() not in a and a.strip() != whole.strip() else []), *(f"His rule: {r}" for r in s.job.d["rules"][-6:]),
            *(f"Known: {f['text'][:300]}" for f in s.tray["facts"][-5:] if f.get("text"))]


def baseline(s):
    """Which tests pass now? Only these can be broken by us."""
    s.job.say("Looking at the program and running its tests")
    got = codetests.run_all(s)
    s.d["fine"] = sorted(n for n, r in got.items() if r["ok"])
    s.d["bad"] = {n: {k: str(r.get(k) or "")[:2500] for k in ("said", "values")} for n, r in got.items() if not r["ok"] and n}
    if "" in got:
        s.d["notes"].append(f"The project's tests could not be run: {signs.last_words(got['']['said'], 200)}")
    s.d["ran"] = []
    s.d["lived"] = []
    for line in codeview.to_try(s) if s.d["kind"] != "make" else ():
        check = {"says": "", "python": "", "command": line, "path": "", "has": ""}
        if checks.wrong_with(check):
            continue
        s.job.say(f"Looking what happens: {line}")
        state, said, _need = codework.run(s, check, most=40)
        s.d["ran"].append({"line": line, "said": signs.last_words(said, 1200), "crash": state == "wrong"})
        if state == "right":
            s.d["lived"].append({**check, "how": "command", "says": f"{line} still runs"})
    return ("nothing there" if s.d["kind"] == "make" else "ok"), f"{len(s.d['fine'])} tests pass, {len(s.d['bad'])} fail" if got else "no tests"


# ---------- 2 where ----------
def where(s):
    """Small = all of it is shown. Else the places are offered, best first."""
    d, small = s.d, codeview.everything(s)
    if small and not d.get("again"):
        d["places"] = [[n, ""] for n in small]
        return "ok", "small enough to be shown whole"
    stops = [r["said"] for r in d["ran"] if r["crash"] and codeput.crash(r["said"])]
    if stops and not d.get("again") and d["kind"] == "fix" and (spots := at_the_error(s, stops[0])):
        d["places"] = spots
        return "ok", "the error names the place: " + ", ".join(f"{f}:{q}" for f, q in spots)
    failing, extra, rows = list(d["bad"]), "", []
    for _turn in range(3):
        if d["helpers"]:
            all_ = codeview.places(s, d["said"], failing, extra)
            rows, lines = [[r["file"], r["q"]] for r in all_[:PLACES]], [codeview.line_of(r) for r in all_[:PLACES]]
        else:
            rows = [[n, ""] for n in codeview.code_files(s)[:60]]
            lines = [f"{n} ({codeview.text_of(s, n).count(chr(10)) + 1} lines)" for n, _q in rows]
        tried = [f"- {', '.join(x['files'])}: {x['cause'][:140]}: {x['how'][:140]}" for x in d["tries"][-4:]]
        got = s.ask([*wish(s), *([f"What it says:\n{signs.last_words(d['said'], 1200)}"] if d["said"] else []), *(["These changes did not help, so it may be somewhere else:", *tried] if tried else []), "",
                     "Places in the program" + (" (the app thinks the first ones matter most):" if d["helpers"] else ":"), *(f"{i}. {x}" for i, x in enumerate(lines, 1)), "",
                     "One question: which of them must be seen to do this job? 1 to 4 numbers, the best first.", "- look_for: \"\"; only when none of them fits: words that stand in the right place, and the app looks again."], o(pick=l(N, 4), look_for=T))
        picked = [rows[n - 1] for n in dict.fromkeys(got.get("pick") or []) if 1 <= n <= len(rows)]
        if picked or not got.get("look_for") or not d["helpers"]:
            break
        extra = got["look_for"]
    d["again"] = False
    d["places"] = picked or rows[:3]
    return ("ok" if d["places"] else "nothing"), ", ".join(f"{f}:{q}" if q else f for f, q in d["places"])


def at_the_error(s, said: str) -> list:
    """The functions an error went through, the innermost first; no tests."""
    out = []
    for name, n in reversed(codeview.where_it_stops(s, said)[-5:]):
        if not codeview.is_test(name):
            q = next((x["q"] for x in reversed(codeview.defs(name, codeview.text_of(s, name))) if x["line"] <= n <= x["end"] and x["kind"] != "class"), "")
            out += [[name, q]] if [name, q] not in out else []
    return out[:3]


# ---------- 3 see it ----------
def happened(s) -> list[str]:
    """What the app saw when it did what he does."""
    return [] if not s.d["helpers"] else [f"The app ran {r['line']} just now. It says:\n{r['said'] or '(nothing)'}" for r in s.d["ran"]]


def seen(s) -> list[str]:
    """The code of the places, and what belongs to them."""
    return [*codeview.view(s, s.d["places"]), *codeview.around(s, s.d["places"])]


def given(s):
    """The caller named a command already?"""
    line = str(s.args.get("check") or "").strip()
    if not line and (own := by_itself(s)):
        s.d["check"] = own
        return "yes", checks.words(own) if own["how"] != "test" else own["test"]
    s.d["check"] = {"says": "", "python": "", "command": line, "path": "", "has": ""} if line else None
    if not line or checks.wrong_with(s.d["check"]) or not re.match(r"[\w./\\\"'&-]+(?:\s|$)", line) or not (s.job.box.program(line.split()[0].strip("\"'&")) or Path(s.job.root, line.split()[0]).is_file()):
        s.d["check"] = None
        return "no", ""
    return "yes", line


TESTS = re.compile(r"\btests?\b[^.!?\n]{0,40}\b(?:fail\w*|pass|red|broken|green|run again)\b|\bfailing tests?\b", re.I)
CRASH = re.compile(r"\b(?:crash\w*|traceback|exception|\w+Error|stops with an error|st\u00fcrzt ab|absturz)\b", re.I)
RESULT = re.compile(r"\b(?:should (?:be|say|give|print|show|have)|instead of|wrong|in place of|must (?:say|be|print|show)|but it says)\b", re.I)


def by_itself(s) -> dict | None:
    """Some complaints say themselves how one sees it, and nothing has to be made up. "It crashes": it must end without an error. "The tests fail": they must pass.
    (12-24: the first change was right, then five more ran after a sum that the model had made up for its check.)"""
    d, goal = s.d, s.args["goal"]
    if d["kind"] != "fix":
        return None
    if d["bad"] and TESTS.search(goal):
        first = next((n for n in d["bad"] if "::" in n), "")
        if first:
            d["all_tests"] = True
            return a_test(first)
    down = [r for r in d["ran"] if r["crash"] and codeput.crash(r["said"])]
    if down and CRASH.search(goal) and not RESULT.search(goal):
        return {"says": f"{down[0]['line']} runs without an error", "python": "", "how": "command", "command": down[0]["line"], "path": "", "has": ""}
    return None


def a_test(name: str) -> dict:
    return {"how": "test", "test": name, "says": f"the test {name.split('.')[-1]} passes", "command": "", "path": "", "has": ""}


def tidy(s, g: dict) -> str:
    """What the model wrote as a command or as words to find, put right where it is clear what is meant; else what is wrong with it."""
    for key in ("command", "has", "python"):
        if g.get(key):
            g[key] = re.sub("[\u201c\u201d\u201e]", '"', g[key]) if key != "python" else g[key]
    if g.get("way") == "command":
        rows = [x.strip() for x in re.split(r"\s*(?:;|\n)\s*", g.get("command") or "") if x.strip()]
        first = lambda x: re.split(r"\s", x, maxsplit=1)[0].strip("\"'&.\\/")   # noqa: E731
        starts = lambda x: bool(first(x)) and (s.job.box.program(first(x)) or Path(s.job.root, first(x)).is_file() or re.match(r"(?:\$|if\b|cd\b|\w+-\w+)", x))   # noqa: E731
        if len(rows) > 1 and starts(rows[0]) and not all(starts(x) for x in rows):      # "python hours.py; ann: 8:45": what must come out stood in the command
            k = next(i for i, x in enumerate(rows) if not starts(x))
            g["command"] = "; ".join(rows[:k])
            g["has"] = g.get("has") or "\n".join(rows[k:])
        if re.fullmatch(r"\W*(?:with(?:out)? )?(?:no|an|any)?\s*(?:errors?|crash|traceback|output)\W*", g.get("has") or "", re.I):
            g["has"] = ""
        if re.search(r"\bnot in (?:the )?output\b|\b(?:is|are) (?:not )?(?:shown|printed|there)\b", g.get("has") or "", re.I):
            return "has: only the words that the program itself prints, nothing about them. What must not be there needs python"
    goal = f"{s.args['goal']} {s.job.d.get('wish') or ''}".lower().replace("\\", "/")
    text = f"{g.get('command') or ''}\n{g.get('python') or ''}".replace("\\\\", "/").replace("\\", "/")
    root = str(s.job.root).lower().replace("\\", "/")
    for far in re.findall(r"(?<![\w/])[A-Za-z]:/[^\s\"'|;,)]*", text):
        if not far.lower().startswith(root) and far.lower().rstrip("/") not in goal:
            return f"{far} is outside of the project: a check touches nothing there. Samples and results go into a folder of tempfile (python)"
    return ""


def by_blanks(s):
    """The check as blanks (checkform.py): the model says what is run and what must come out, the app does the rest."""
    d = s.d
    tests = list(d["bad"])[:12] if d["kind"] == "fix" and not d.get("no_test") else []

    def look(lines: str) -> str:
        """The app runs it as the program is now; "" = it says nothing."""
        file, got = checks.script(s.job, "pass").with_name("says.txt"), []      # beside the scripts of this job
        file.unlink(missing_ok=True)
        code = checkform.LOOK_RUN.replace("{lines}", lines)

        def fetch() -> None:
            got.append(file.read_text(encoding="utf-8", errors="replace") if file.is_file() else "")
        with codework.trial(s):
            state, said, _need = codework.run(s, {"says": "", "how": "python", "command": code, "path": "", "has": ""}, fetch)
        if state == "broken" and LOCKED.search(said):
            d["locked"] = said
        return got[0] if got and got[0] else "" if state == "right" else said
    now = [f"Only this is still missing: {d['missing']}"] if d.get("missing") else []
    what, got = checkform.ask(s, [*wish(s), *now], seen(s), tests, look)
    if d.get("locked"):
        d["check"] = {"says": "", "how": "command", "command": "python -V", "path": "", "has": ""}
        return "ok", "not allowed"
    if what == "test":
        d["check"] = a_test(got)
        return "ok", got
    if d.get("missing") and what in ("nothing to do", "none") and d["keep"]:      # it was not missing, or nobody can show that it is: what was proved stands (12-24: "a rule for less than 100 is missing", and it stood there; the right program was called half done)
        d["notes"] += [f"Not sure: {d['missing'][:200]}. No look showed that it is missing."] if what == "none" else []
        d["missing"] = ""
        d["check"] = d["keep"].pop()
        return "ok", got
    if what == "nothing to do":
        return "nothing to do", got
    if what == "none":
        return "none", got
    d["check"] = got
    return "ok", got["says"]


def show_how(s):
    """One question: which small check shows it?"""
    d = s.d
    if s.job.use.get("check_form") == "blanks":
        return by_blanks(s)
    fix, bad = d["kind"] == "fix", list(d["bad"])[:12]
    test = o(way=one("a test that fails already"), test=one(*bad)) if bad and not d.get("no_test") else None
    done = o(way=one("nothing is to be done"), says=T) if d.get("passes") else None
    forms = [x for x in (test, o(way=one("python"), says=T, python=RAW), o(way=one("command"), says=T, command=RAW, has=RAW), o(way=one("text in a file"), says=T, path=RAW, has=RAW), done) if x]
    node = bool(s.job.box.program("node"))

    def ok(g) -> str:
        if g.get("way") == "a test that fails already":
            return "" if g.get("test") else "which test?"
        if g.get("way") == "nothing is to be done":
            return "" if len(g.get("says") or "") > 8 else "says: what shows that?"
        if g.get("way") == "command":                 # 12-24, real model: command "python basket.py list.txt; must contain 7.5": the wish stood in the command
            m = re.match(r"(.+?)\s*(?:[;,]|&&|->|=>)\s*(?:it )?(?:must|should) (?:contain|say|print|show|be)\b:?\s*(.*)$", g.get("command") or "", re.S | re.I)
            if m:
                g["command"], g["has"] = m[1].strip(), m[2].strip() or g.get("has") or ""
            g["has"] = re.sub(r"^\W*(?:it )?(?:must|should) (?:contain|say|print|show|be)\b:?\s*", "", g.get("has") or "", flags=re.I).strip(" \"'")
        if why := tidy(s, g):
            return why
        c = build(g)
        if g.get("way") == "text in a file":
            if str(g.get("path")).endswith((".py", ".pyw")) or node and str(g.get("path")).endswith(".js"):
                return "how a program is written shows nothing: run it, or import it and use it"
            if not (g.get("has") or "").strip():
                return "has: which words must stand there?"
        why = checks.wrong_with(c)
        if why.startswith("this reads how the code is written") and not node and re.search(r"\.(?:js|html?|ps1|bat|css)[\"']", c.get("command") or ""):
            why = ""                                  # there is nothing here that could run it
        if not why and c["how"] == "command" and d["kind"] != "fix" and not c.get("has") and "unittest" not in c["command"]:
            why = "has: a word or a figure that must come out, so that one sees what it does"
        if not why and any(checks.same(c, x) for x in d.get("dropped", [])):
            why = "^that check was tried already: " + (d.get("why_new") or "it did not show it")
        if not why and (strange := checks.invented(s, dict(c))):
            why = "~" + strange.lstrip("^")
        return why
    now = f"Only this is still missing: {d['missing']}" if d.get("missing") else ""
    code = seen(s)
    ask = ("One question: which check shows the fault? It must FAIL now, and pass when he has what he wants." if fix else
           "One question: how does one see that this is done? A check that uses the new program as he would." if d["kind"] == "make" else "One question: how does one see that it is done? A check that FAILS now, because it is not there yet, and passes when it is.")
    got = s.ask([*wish(s), *([now] if now else []), *codeview.listing(s), *([f"It is started with: {'; '.join(codeview.how_started(s))}"] if codeview.how_started(s) else []), *happened(s), *code,
                 *(["Tests that fail now:", *(f"- {n}: {signs.last_words(d['bad'][n]['said'], 160).splitlines()[-1]}" for n in bad)] if test else []), *(["The app about the last check:", d["why_new"][:1500]] if d.get("why_new") else []), "", ask,
                 *(["- a test that fails already: when one of them shows just this. Nothing has to be written then."] if test else []),
                 "- python: a few lines that import the project's code and use it, or start the program with subprocess ([sys.executable, \"x.py\", ...]), and end with assert WHAT MUST BE TRUE, \"what is wrong\". The app runs them in the project's folder. Data they need they write into a folder of tempfile, never into the project." + (" Best with a second small example of your own, worked out by hand." if d["kind"] == "make" else ""),
                 "- command: one call as he would make it, for example python x.py; has: words or figures it must say, \"\" = it must only end without an error.", "- text in a file: only for pages, settings and scripts that can not be run here. path; has: what must stand in it.",
                 *(["- nothing is to be done: when what the app saw shows that it is right already. says: what shows it."] if done else []),
                 "- says: one short sentence for him, who knows no programs: what is so when it is right.", "- The right result is worked out from his words and his data, not from what the program says now. Nothing he did not ask for."],
                either(*forms), ok=ok, tokens=4000, think=bool(d.get("passes") or d.get("dropped")))
    if got.get("way") == "nothing is to be done":
        return "nothing to do", got.get("says") or ""
    if got.get("way") == "a test that fails already":
        d["check"] = a_test(got["test"])
        return "ok", got["test"]
    c = build(got) if got.get("way") else {}
    if not c or checks.wrong_with(c):
        return "none", "no usable check came"
    d["check"] = c
    return "ok", checks.words(c)


def build(g: dict) -> dict:
    way = g.get("way")
    return {"says": g.get("says") or "", "python": g.get("python") or "" if way == "python" else "", "command": g.get("command") or "" if way == "command" else "", "path": (g.get("path") or "") if way == "text in a file" else "", "has": g.get("has") or "" if way != "python" else ""}


def judge(s, check: dict) -> tuple[str, str, dict | None]:
    """right | wrong | broken | need, what it said. A test of the project is a check like any other."""
    if check["how"] != "test":
        return codework.run(s, check)
    file = check["test"].split("::")[0]
    got = codetests.run_all(s, [file])
    row = got.get(check["test"]) or next((r for n, r in got.items() if not r["ok"]), None)
    if row is None:
        return "broken", "this test does not run any more", None
    return ("right", "the test passes", None) if row["ok"] and check["test"] in got else ("wrong", row["said"] + (f"\nThe values {row['values']}" if row.get("values") and s.d["helpers"] else ""), None)


def drop(s, why: str) -> None:
    """This check is not used any more. What was tried under it may be tried again."""
    for x in s.d["tries"]:
        x["mark"] = ""
    s.d.setdefault("dropped", []).append(dict(s.d["check"]))
    s.d["why_new"], s.d["no_test"] = why, s.d.get("no_test") or s.d["check"]["how"] == "test"


def see(s):
    """The app runs it: does it fail? Then it can show when it is right. For something new there is nothing to fail yet."""
    d, c = s.d, s.d["check"]
    s.job.say("Looking whether the check shows it")
    with codework.trial(s):
        state, said, need = judge(s, c)
    line = signs.last_words(said, 1500)
    if state == "broken" and LOCKED.search(said):     # no other check would be allowed either
        d["no"] = "to see whether a program is right it must be run, and " + ("you said no" if "you did" in said else "your settings do not allow that (Tools page)")
        return "in the way", said[:200]
    if state == "need" and d["kind"] != "make" and not d["now"]:
        d["need"] = need
        return "in the way", need["what"]
    if state == "broken":
        drop(s, f"This check could not be used: {checks.words(c) if c['how'] != 'test' else c['test']}\nIt says: {line}")
        return "bad check", line
    if state == "right" and d.get("missing"):         # it was not missing at all
        d["missing"] = ""
        d["keep"].append(c)
        return "it is there", line
    if state == "right" and not d["now"]:
        if c.get("command", "-") == str(s.args.get("check") or "").strip():
            d["keep"].append(c)                       # his own command must also be right in the end
        d["passes"] = d.get("passes", 0) + 1
        d["shown"] = {"check": c, "said": line}
        drop(s, f"This check passes already, before anything was done: {checks.words(c) if c['how'] != 'test' else c['test']}\nIt says: {line}\n" + ("So it does not show the fault. What does he do, and what comes out wrong?" if d["kind"] == "fix" else "So it can not show that something new is there. Or is it there already?"))
        return ("bad check" if d["passes"] < 3 else "never fails"), line
    if state == "right":                              # right with what stands already: now the tests as well
        d["move"] = {"cause": d["tries"][-1]["cause"] if d["tries"] else "", "new": {}, "mark": "", "files": list(d["now"]), "diff": ""}
        return "right", line
    d["said"], d["key"], d["passes"], d["why_new"] = said, codeput.key_of(said), 0, ""
    if d["helpers"]:                                  # the lines the error names are always among what is shown
        spots = at_the_error(s, said)
        d["places"] = [*spots, *(p for p in d["places"] if p not in spots)][:7]
    if last := d.pop("retry", None):                  # only the check was wrong: the change is looked at again with the new one
        d["move"] = last
        return "the last change again", line
    return "it fails", line


# ---------- 4 one change ----------
def spans(s) -> dict:
    """Which lines of a file the model has seen, for old lines that stand in several places."""
    out: dict = {}
    for f, q in s.d["places"]:
        row = next((x for x in codeview.defs(f, codeview.text_of(s, f)) if x["q"] == q), None) if q else None
        if row:
            out.setdefault(f, []).append((row["line"], row["end"]))
    return out


def tried(s) -> list[str]:
    gone, stands = [x for x in s.d["tries"] if not x.get("stands")], [x for x in s.d["tries"] if x.get("stands") and s.d["now"]]
    rows = [f"- {x['cause'][:200]}\n{x['diff'][:500]}\n  what came of it: {x['how'][:500]}" for x in gone[-3:]]
    return [*(["Done already, it stands in the code above:", *(f"- {x['cause'][:200]}" for x in stands[-4:])] if stands else []),
            *(["Tried, did not help, and was taken off again (the code above is without it):", *(f"- {x['cause'][:120]}: {x['how'][:120]}" for x in gone[:-3]), *rows] if gone else [])]


def change(s):
    """One question: which lines? The app puts them in; what can not be used is said at once."""
    d, c = s.d, s.d.get("check")
    make = d["kind"] == "make" and not d["now"]
    files = list(dict.fromkeys(f for f, _q in d["places"]))
    if d["helpers"] and not make:                     # a test he may change is shown as well
        files += [n for n in d["may"] if n not in files]
    marks = {x["mark"] for x in d["tries"]}
    old_file = {"type": "string", "enum": files} if files else {**RAW, "maxLength": 200}
    items = [o(how=one("new file"), path={**RAW, "maxLength": 200}, text=RAW)]
    if files:
        items = [o(how=one("replace lines"), file=old_file, old=RAW, new=RAW), o(how=one("add a function"), file=old_file, into=T, text=RAW), *items]
    forms = [o(cause=T, do=one("change"), changes=l(either(*items), 8, 1))]
    looks = d["helpers"] and d.get("looks", 0) < 4 or not d["helpers"] and d.get("looks", 0) < 2
    if not make and looks:
        forms.append(o(cause=T, do=one("show me more"), what=T))
    doubt = c and not make and not str(s.args.get("check") or "").strip() == c.get("command", "-") and d.get("doubts", 0) < 2
    if doubt:
        forms.append(o(cause=T, do=one("the test or check is wrong"), what=T))
    made: dict = {}
    heard: set = set()

    def ok(g) -> str:
        made.clear()
        if g.get("do") == "show me more":
            return "" if len(g.get("what") or "") > 1 else "what: the name of a function or a file"
        if g.get("do") == "the test or check is wrong":
            return "" if len(g.get("what") or "") > 10 else "what: what is wrong with it?"
        try:
            new = codeput.apply(s, g.get("changes") or [], spans(s), trust=json.dumps(g, sort_keys=True) in heard)
        except ValueError as exc:
            heard.add(json.dumps(g, sort_keys=True))
            return str(exc)
        if mark(new) in marks:
            old = next(x for x in d["tries"] if x["mark"] == mark(new))
            return f"^just this was tried already, and it brought: {old['how'][:300]}. Another idea is needed"
        made.update(new)
        return ""
    shown = [f for f in d["may"] if f not in {f for f, _q in d["places"]}] if d["helpers"] else []
    test = codeview.test_source(s, c["test"]) if c and c["how"] == "test" and d["helpers"] else ""
    code = [*codeview.view(s, d["places"]), *(codeview.view(s, [[f, ""] for f in shown], 5000)), *codeview.around(s, d["places"])] if d["places"] else [*codeview.listing(s), *codeview.beginnings(s)]
    how = f"What must be so in the end: {checks.words(c) if c['how'] != 'test' else c['says']}" if c else ""
    got = s.ask([*wish(s), *([f"Only this is still missing: {d['missing']}"] if d.get("missing") else []), *([how] if how else []), *([f"The test:\n{test}"] if test else []), *([f"Now it fails. It says:\n{signs.last_words(d['said'], 2200)}"] if d["said"] else []),
                 *(codeview.nearly(s, d["said"]) if d["helpers"] else []), *(["Tests that must go on passing: " + ", ".join(n.split("::")[-1] for n in d["fine"][:25])] if d["fine"] and d["helpers"] else []), "", *code, "", *tried(s), *(f"The app: {x}" for x in d.pop("back", [])), "",
                 "One question: which change makes it right?" if not make else "One question: how does the program look? Write it whole, in one file when it is small. Only Python's own library, unless he names another. A name for the file that says what it does.",
                 "- cause: one sentence: " + ("what is wrong in the program, and why that gives this." if d["kind"] == "fix" else "what you do and where."),
                 *(["- changes: one new file, or two when it needs them. path; text = the whole file, all of it real code."] if make else
                   ["- changes: mostly one. Several only when they work only together (a function and the one that calls it).", *(f"- {k}: {v}." for k, v in HOW.items() if files or k == "new file"), "- As small as it can be: all other lines stay as they are. Real code only, no \"...\" for lines you leave out."]),
                 *(["- show me more: when the right place is not shown above. what: the name of the function or file."] if not make and looks else []), *(["- the test or check is wrong: only when it asks for something he does not want. what: what is wrong with it."] if doubt else [])],
                either(*forms), ok=ok, tokens=9000, think=bool(d["tries"]))
    if got.get("do") == "show me more":
        d["looks"] = d.get("looks", 0) + 1
        return more(s, got["what"])
    if got.get("do") == "the test or check is wrong":
        d["doubts"] = d.get("doubts", 0) + 1
        d["accused"] = got["what"]
        return ("a test is meant" if c["how"] == "test" else "the check is wrong"), got["what"]
    if not made:
        d["empty"] = d.get("empty", 0) + 1
        return "nothing", "no change that can be used came"
    d["empty"] = 0
    d["move"] = {"cause": got.get("cause") or "", "new": dict(made), "mark": mark(made), "files": list(made), "diff": "\n".join(f"{n}:\n{codeput.diff(codeview.text_of(s, n), t)}" for n, t in made.items())[:1500]}
    return "a change", f"{', '.join(made)}: {d['move']['cause']}"


def mark(new: dict) -> str:
    return hashlib.sha1(json.dumps(sorted(new.items())).encode("utf-8", "replace")).hexdigest()[:14]


def more(s, what: str):
    """He wants to see another place: found by its name, or by its words."""
    d, have = s.d, {tuple(p) for p in s.d["places"]}
    name = re.sub(r"\(.*", "", what.strip().strip("`\"'"))
    found = [[n, ""] for n in codeview.code_files(s) if name.lower() in (n.lower(), Path(n).name.lower(), Path(n).stem.lower())]
    if d["helpers"] and not found:
        found = [[n, x["q"]] for n in codeview.code_files(s) for x in codeview.defs(n, codeview.text_of(s, n)) if re.search(rf"(?<!\w){re.escape(x['name'])}(?!\w)", what) and len(x["name"]) > 2][:3]
        found = found or [[r["file"], r["q"]] for r in codeview.places(s, "", (), what)[:4]]
    fresh = [p for p in found if tuple(p) not in have][:3]
    if not fresh:
        d.setdefault("back", []).append(f"about {what[:100]!r}: there is nothing more than what is shown" + (f". The files are: {', '.join(codeview.code_files(s)[:30])}" if not found else ""))
        return "nothing more", what[:100]
    d["places"] = [*fresh, *d["places"]][:8]
    return "more to see", ", ".join(f"{f}:{q}" for f, q in fresh)


# ---------- 5 is it right? ----------
def try_it(s):
    """The change goes in, the check runs, then the tests that passed before; and all of it comes off again until it is proved."""
    d, m = s.d, s.d["move"]
    if gone := codework.others_hand(s) if not d.get("on_disk") else []:
        for n in gone:
            d["was"].pop(n, None)
            d["now"].pop(n, None)
        d.setdefault("back", []).append(f"{', '.join(gone)} was changed by somebody else just now; it is shown as it is now")
        return "changed outside", ", ".join(gone)
    for n, text in m["new"].items():
        if why := codework.allowed(s, n, text):
            d["no"] = why
            return "not allowed", why
    whole = {**d["now"], **m["new"]}
    s.job.say(f"Trying a change of {', '.join(m['files'])}")
    broke, checked = {}, d.get("check")
    try:
        with codework.trial(s, whole):
            state, said, need = judge(s, checked) if checked else ("right", "", None)
            if state == "right":
                for c in d["keep"]:                   # what was right before
                    other, words, _n = judge(s, c)
                    if other != "right":
                        broke[c.get("test") or c.get("says") or "an earlier check"] = {"ok": False, "said": words}
                for c in d.get("lived", []):
                    other, words, _n = judge(s, c)
                    if other == "wrong" and codeput.crash(words):
                        broke[c["says"]] = {"ok": False, "said": f"this worked before the change, and now it stops: {words}"}
                if d["fine"] or d["may"]:
                    after = codetests.run_all(s)
                    broke |= {n: after.get(n) or {"said": "it does not run any more"} for n in d["fine"] if not (after.get(n) or {}).get("ok")}
                    if broke and len(broke) < 6:      # once more, for a test that throws dice
                        again = codetests.run_all(s, sorted({n.split("::")[0] for n in broke if "::" in n}))
                        broke = {n: r for n, r in broke.items() if not (again.get(n) or {}).get("ok")}
                    broke |= {n: r for n, r in after.items() if not r["ok"] and n not in d["bad"] and n not in d["fine"] and n}
    except OSError as exc:                            # an editor holds the file, the disk is full
        d["need"] = {"kind": "broken", "what": f"the file can not be written: {exc}"}
        return "in the way", str(exc)
    row = {k: m[k] for k in ("cause", "files", "diff", "mark")}
    if not m["new"] and d["tries"]:                   # nothing new, only looked at again
        row = {**d["tries"].pop(), "mark": "", "stands": True}
    if not checked and m["new"]:                                   # a new program: it is there, now one looks at it
        d["now"], d["places"] = whole, [[n, ""] for n in whole]
        d["tries"].append({**row, "how": "written", "stands": True})
        return "written", ", ".join(whole)
    if state == "need" and not (d["now"] or d["tries"]) and d["kind"] != "make":
        d["need"] = need
        return "in the way", need["what"]
    if state == "broken" and LOCKED.search(said):
        d["no"] = "to see whether a program is right it must be run, and " + ("you said no" if "you did" in said else "your settings do not allow that (Tools page)")
        return "not allowed", said[:200]
    if state == "broken":
        d["retry"] = m if m["new"] else None
        drop(s, f"This check could not be used: {checks.words(checked) if checked['how'] != 'test' else checked['test']}\nIt says: {signs.last_words(said, 800)}")
        return "bad check", signs.last_words(said, 200)
    if state == "right" and broke:
        lines = [f"{n}: {signs.last_words(r.get('said') or '', 700)}" for n, r in list(broke.items())[:3]]
        d["tries"].append({**row, "how": f"it does what he wants, but it breaks what was right before: {' / '.join(lines)}"[:900]})
        d["held"], d["broke"], d["same"] = whole, list(broke), 0
        return "breaks others", "; ".join(broke)
    if state == "right":
        d["now"], d["good"], d["proof"], d["missing"] = whole, dict(whole), signs.last_words(said, 300), ""
        d["tries"].append({**row, "how": "right"})
        return "right", d["proof"]
    said = said or "it is still not right"
    d["last_said"] = said
    key = codeput.key_of(said)
    if key == d["key"]:
        d["same"] += 1
        d["tries"].append({**row, "how": f"no difference, it still says: {signs.last_words(said, 300)}"})      # d["said"] stays: it belongs to the program as it is shown
        return "the same", signs.last_words(said, 200)
    slip = codeput.crash(said)
    d["tries"].append({**row, "how": f"now it says something else: {signs.last_words(said, 400)}"})
    if slip and (codeput.SLIP.search(slip) or not codeput.crash(d["said"])):      # it gave a wrong result before, and now it stops: no step forward. On with the program as it was, and the slip is told
        d["same"] += 1
        return "the same", slip
    d["tries"][-1]["stands"] = True
    d["now"], d["said"], d["key"], d["same"] = whole, said, key, 0
    return "further", signs.last_words(said, 200)


def which_is_wrong(s):
    """A test and the wish do not fit. The model says which one is wrong, and shows the words of the user or of the project's own notes that say so: a test is never bent to please a change."""
    d = s.d
    names = [n for n in (d.get("broke") or [d["check"].get("test") or ""]) if "::" in n][:3]
    if not names:                                     # a call that worked before: there is nothing to ask
        d["held"], d["broke"] = None, []
        d.setdefault("back", []).append(f"the last change broke what worked before: {d['tries'][-1]['how'][:500]}" if d["tries"] else "what was right before must stay right")
        return "the program", ""
    texts = {n: codeview.text_of(s, n) for n in codeview.code_files(s) if not codeview.is_test(n)}
    notes = [f"--- {n}\n{t[:2500]}" for n, t in texts.items() if n.lower().endswith((".md", ".txt", ".rst"))][:3]
    flat = lambda t: " ".join(re.sub(r"[^\w]+", " ", str(t).lower()).split())   # noqa: E731
    known = flat(" ".join([s.args["goal"], str(s.job.d.get("wish")), *s.job.d["rules"], *(t for n, t in texts.items() if n.lower().endswith((".md", ".txt", ".rst"))), *re.findall(r"\"\"\".*?\"\"\"|#[^\n]*", "\n".join(t for n, t in texts.items() if n.endswith(".py")), re.S)]))

    def ok(g) -> str:
        if g.get("wrong") != "the test":
            return ""
        w = flat(g.get("words"))
        return "" if len(w) > 7 and w in known else "words: copy the words of the user, or of the project's notes, that say what is right. They do not stand there like that. When nothing says so, the program is wrong"
    got = s.ask([*wish(s), *([f"About it was said: {d['accused']}"] if d.get("accused") else []), *(f"The test {n}:\n{codeview.test_source(s, n)}" for n in names), *([f"A change that did what he wants broke it:\n{d['tries'][-1]['diff'][:900]}"] if d.get("held") and d["tries"] else []), *codeview.view(s, d["places"][:3], 7000), *notes, "",
                 "One question: which one is wrong, the test or the program?", "- the test: only when it holds an old rule that he has changed with this job, or says something else than he or the project's notes say.", "- words: then the words that show it, copied from his message or the notes, with the figure in them. Else \"\"."],
                o(wrong=one("the program", "the test"), words=T), ok=ok, think=True)
    d["accused"] = ""
    held, d["held"], d["broke"] = d.get("held"), None, []
    files = list(dict.fromkeys(n.split("::")[0] for n in names))
    if got.get("wrong") != "the test" or not files:
        d.setdefault("back", []).append(f"the test {', '.join(n.split('::')[-1] for n in names)} is right: it must pass as it is" if names else "what was right before must stay right")
        return "the program", ""
    d["may"] = list(dict.fromkeys([*d["may"], *files]))
    d["places"] = [*[[n.split("::")[0], n.split("::")[1]] for n in names], *d["places"]][:8]
    d["old_rule"] = f"the test {', '.join(n.split('::')[-1] for n in names)} said something else than \"{got.get('words')}\", so it was changed as well"
    if held:                                          # the change was right; now the test follows
        d["now"] = held
        d["said"] = "The program does what he wants now. This test still holds the old rule: " + ", ".join(names)
        d["key"], d["fine"] = codeput.key_of(d["said"]), [n for n in d["fine"] if n not in names]
        d["keep"].append(d["check"])
        d["check"] = {"how": "test", "test": names[0], "says": f"the test {names[0].split('.')[-1]} passes with the new rule", "command": "", "path": "", "has": ""}
    d.setdefault("back", []).append(f"{', '.join(files)} may be changed now, because of: \"{got.get('words')}\"")
    return "the test", str(got.get("words"))


def new_check(s):
    """It says the check asks for something he does not want: then another one, seen failing first like the first."""
    d = s.d
    d["retry"] = d.get("move") if d["tries"] and d["move"]["new"] else None
    drop(s, f"About this check was said that it is wrong: {checks.words(d['check'])}\nWhy: {d.get('accused')}")
    d["accused"] = ""
    return "ok", ""


def doubt(s):
    """A change did not bring what the check wants. Before the program is changed again: is the check right at all? Asked once for each check that the model made itself."""
    d, c, last = s.d, s.d["check"], s.d["tries"][-1]
    d["asked_check"] = [*d.get("asked_check", []), checks.words(c)]
    got = s.ask([*wish(s), "", f"The check that the app runs: {checks.words(c)}", "", f"This change was made: {last['cause'][:300]}\n{last['diff'][:1200]}", "", f"With it the check says:\n{signs.last_words(d.get('last_said') or d['said'], 1800)}", "",
                 *codeview.view(s, d["places"][:4], 9000), *codeview.listing(s, 30), "", "One question: who is wrong now, the check or the program?",
                 "- the check: it wants a figure or a text that does not follow from his words and his data (work it out again), it starts the program in a wrong way, or it looks at other data than it thinks. - the program: the change is not right or not enough.",
                 "- why: one sentence, with the figures."], o(wrong=one("the check", "the program"), why=T), think=True)
    if got.get("wrong") == "the check" and len(got.get("why") or "") > 10:
        d["accused"] = got["why"]
        return "the check", got["why"]
    if got.get("why"):
        d.setdefault("back", []).append(f"the check was looked at again, it is right. {got['why'][:300]}")
    return "the program", got.get("why") or ""


def left(s):
    """Any changes left, and is it worth to look at the same place again?"""
    d = s.d
    c = d.get("check")
    if c and c["how"] in ("command", "python") and d["tries"] and d["tries"][-1].get("diff") and c.get("command", "-") != str(s.args.get("check") or "").strip() and not (by := by_itself(s) or {}).get("command") == c["command"] and checks.words(c) not in d.get("asked_check", []) and len(d.get("asked_check", [])) < 3 and len(d["tries"]) < d["budget"]:
        return "is the check right", ""
    if len(d["tries"]) >= d["budget"] or d.get("empty", 0) >= 3:
        return "no more", f"{len(d['tries'])} changes"
    if d["same"] >= 2 and d.get("moved", 0) < 2:
        d["same"], d["again"], d["moved"] = 0, True, d.get("moved", 0) + 1
        return "somewhere else", "two changes brought nothing"
    return "yes", f"{len(d['tries'])} of {d['budget']}"


# ---------- 6 all of it? ----------
def all_there(s):
    """One question for something new: what of his wish is not in it? Each word must be his; and a check has to show that it is missing."""
    d = s.d
    if d.get("all_tests"):                            # "the tests fail": all of them, one after the other
        with codework.trial(s):
            still = [n for n, r in codetests.run_all(s).items() if n in d["bad"] and not r["ok"]]
        if still and d["budget"] < CHANGES + 4 * MORE:
            d["keep"].append(d["check"])
            d.update(check=a_test(still[0]), budget=d["budget"] + MORE, same=0)
            return "the next test", still[0]
    if d["kind"] == "fix" or d.get("asked_all", 0) >= 2:
        return "all", ""
    d["asked_all"] = d.get("asked_all", 0) + 1
    flat = lambda t: " ".join(re.findall(r"\w+", str(t).lower()))   # noqa: E731
    got = s.ask([*wish(s), "", "This was made:", *codeview.view(s, [[n, ""] for n in d["now"]], 14000), f"The app has seen that this is so: {'; '.join(checks.plain(c) if c['how'] != 'test' else c['says'] for c in [*d['keep'], d['check']])}", "",
                 "One question: what did he ask for that is not in it yet? Go through his words one by one, with every figure and condition.", "- missing: his own words for it, copied from the job, and what is not there. [] when all of it is there. No wishes of your own."],
                o(missing=l(o(words=T, what=T), 3)), ok=lambda g: "~words: copy them from the job: " + ", ".join(repr(m["words"][:40]) for m in g["missing"] if flat(m.get("words")) not in flat(s.args["goal"])) if any(flat(m.get("words")) not in flat(s.args["goal"]) or not flat(m.get("words")) for m in g.get("missing") or []) else "")
    rows = [m for m in got.get("missing") or [] if flat(m.get("words")) and flat(m["words"]) in flat(s.args["goal"])]
    if not rows:
        return "all", ""
    d["missing"] = "; ".join(f"{m['words']}: {m.get('what') or ''}" for m in rows)[:600]
    d["keep"].append(d["check"])
    d.update(dropped=[], why_new="", passes=0, no_test=True, budget=min(d["budget"] + MORE, CHANGES + 2 * MORE), same=0)
    return "something is missing", d["missing"]


# ---------- 7 a test, saving, the end ----------
def keep_test(s):
    """The check that failed before and passes now goes into the project's tests. It must do both there as well."""
    d = s.d
    if re.search(r"\b(?:no|without|don'?t (?:add|write)(?: any)?) (?:new )?tests?\b", s.args["goal"], re.I) or not d["now"]:
        return "ok", "no test wanted"
    for c in [*d["keep"], d["check"]][-3:]:
        got = codetests.test_from_check(s, c) if c["how"] != "test" and not c.get("form") else None
        if not got:
            continue
        file, text = got
        if codework.allowed(s, file, text):
            continue
        before = set(codeview.names_of_tests(text)) - set(codeview.names_of_tests(codeview.text_of(s, file)))
        with codework.trial(s, {file: text}):
            old = codetests.run_all(s, [file])
        with codework.trial(s, {**d["now"], file: text}):
            new = codetests.run_all(s, [file])
        mine = [n for n in new if n.split(".")[-1].split("::")[-1] in before]
        fails_before = d["kind"] == "make" or any(not (old.get(n) or {}).get("ok") for n in mine) or any(n.endswith("(the file)") for n in old)
        if mine and all(new[n]["ok"] for n in mine) and fails_before and all((new.get(n) or {}).get("ok") for n in d["fine"] if n.startswith(file + "::")):
            d["now"][file] = text
            d["good"] = dict(d["now"])
            d["added"] += [n.split("::")[-1] for n in mine]
    return "ok", ", ".join(d["added"]) or "no test was added"


def save(s):
    d = s.d
    if d.get("good") is not None:
        d["now"] = dict(d["good"])
    for n, text in d["now"].items():
        if why := codework.allowed(s, n, text):
            d["no"] = why
            return "not allowed", why
    d["not_saved"] = codework.save(s)
    return ("ok" if not d["not_saved"] else "failed"), d["not_saved"] or ", ".join(d["now"])


def held_file(s) -> dict:
    """The file that could not be written: use a tool and its FIX IT find out why; the rest follows when it works."""
    name = not_saved(s)
    return {"tool": "write_file", "inputs": {"path": str(codework.full(s, name)), "content": codework.decoded(codework.as_bytes(s, name, s.d["now"][name]))[1]}, "why": f"save the finished change of {name}"}


def not_saved(s) -> str:
    return next((n for n in s.d["now"] if s.d["not_saved"].startswith(n + ":")), next(iter(s.d["now"])))


def close(s):
    d = s.d
    d.setdefault("was", {})
    d.setdefault("now", {})
    codework.recover(s)
    if s.out.get("is"):
        return "ok", s.out["is"]
    good, saved = d.get("good"), d.get("not_saved") == ""
    says = "; ".join(dict.fromkeys(checks.plain(c) if c["how"] != "test" else c["says"] for c in [*d.get("keep", []), *([d["check"]] if d.get("check") else [])]))
    if good and saved:
        changed = codeput.written(s)
        cause = next((x["cause"] for x in reversed(d["tries"]) if x["how"] == "right"), "")
        lines = [f"It is right now: {says}." if d["kind"] == "fix" else f"It is there now: {says}.", *([f"What it was: {cause}"] if d["kind"] == "fix" and cause else []), "Changed: " + "; ".join(changed) + ".",
                 "How the app saw it: " + ("the check failed before and passes now" if d["kind"] != "make" else "the program was run") + (f"; the {len(d['fine'])} tests that passed before still pass" if d["fine"] else "") + ".", *([f"A new test looks after it: {', '.join(d['added'])}."] if d["added"] else []), *([f"To know: {d['old_rule']}."] if d.get("old_rule") else []), *(d["notes"][:2])]
        more_ = {"files": list(d["now"]), "proof": f"{says}: {d.get('proof') or ''}"[:600]}
        if d.get("missing"):
            s.end("partly", result="\n".join(lines), open=d["missing"], why=f"this is not in it yet: {d['missing']}", **more_)
        else:
            s.end("done", result="\n".join(lines), **more_)
        return "ok", s.out["is"]
    as_before = "Nothing was changed: the program is as it was."
    if d.get("no"):
        s.end("impossible", why=f"{d['no']}. {as_before}", said_no="you said no" in d["no"], tried=[])
    elif d.get("need"):
        s.need(d["need"].get("kind") or "broken", f"{d['need'].get('what')}. {as_before}", line=d["need"].get("line") or "")
    elif d.get("nothing"):
        shown = d.get("shown") or {}
        if d["kind"] == "fix":
            s.end("impossible", why=f"I could not see this fault. {d['nothing']} I looked with: {checks.words(shown['check'])[:400] if shown.get('check') and shown['check']['how'] != 'test' else 'its tests'}. {as_before} If it goes wrong for you: what exactly do you do, and what comes out?", tried=[])
        else:
            s.end("done", result=f"It was there already. {d['nothing']} Nothing had to be changed.", files=[], proof=str(shown.get("said") or "")[:300])
    elif good and d.get("not_saved"):
        s.need("broken", f"the change is ready and right, but it could not be saved: {d['not_saved'][:250]}. {as_before}")
    elif d.get("never"):
        s.need("know", f"how one sees it: every check I made passes already. What do you do, what comes out, and what should come out? {as_before}")
    else:
        rows = [f"- {x['cause'][:160]}: {x['how'][:200]}" for x in d.get("tries") or []]
        why = f"I tried {len(rows)} change{'s' * (len(rows) != 1)}, and none made it right" if rows else "no change that can be used came" if d.get("check") else "I found no way to see whether it is right"
        s.end("impossible", why=f"{why}{' (' + d['cut'] + ')' if d.get('cut') else ''}. {as_before}" + (f"\nWhat it says: {signs.last_words(d.get('said') or '', 400)}" if d.get("said") else "") + ("\nTried:\n" + "\n".join(rows[-6:]) if rows else ""), tried=[x["cause"][:200] for x in d.get("tries") or []])
    return "ok", s.out["is"]


def nothing(s):
    s.d["nothing"] = next((t["note"] for t in reversed(s.d["trace"]) if t["step"] == "show_how"), "")
    return "ok", s.d["nothing"]


def never(s):
    """Three checks, all pass. A fault nobody sees is not mended by guessing."""
    s.d["never"] = True
    return "ok", ""


def table() -> Loop:
    most = CHANGES + 2 * MORE
    five = {"done": "save", "partly": "close", "need": "close", "other": "close", "impossible": "close"}
    return Loop(NAME, "Coding", WHAT, "begin", "close", 1, {
        "begin": app("What kind of job is it, and is the folder there?", begin, {"ok": "baseline", "which kind": "kind", "no": "close"}, 1, "close"),
        "kind": model("A fault, something to add, or a new program?", kind, {"ok": "baseline"}, 1, "close"),
        "baseline": app("Look at the project; which tests pass now?", baseline, {"ok": "where", "nothing there": "change"}, 1, "where"),
        "where": model("Which places matter? The app offers them", where, {"ok": "given", "nothing": "given"}, 4, "given"),
        "given": app("Is there a command that shows it already?", given_once, {"yes": "see", "no": "show_how", "had": "change"}, 5, "change"),
        "show_how": model("Which check shows it?", show_how, {"ok": "see", "nothing to do": "nothing", "none": "save_or_not"}, 9, "save_or_not"),
        "see": app("Run it: does it fail, as it must before?", see, {"it fails": "change", "right": "try", "the last change again": "try", "it is there": "keep_test", "bad check": "show_how", "never fails": "never", "in the way": "close"}, 10, "save_or_not"),
        "nothing": app("It is right already", nothing, {"ok": "close"}, 1, "close"),
        "never": app("No check shows it: you are asked how one sees it", never, {"ok": "close"}, 1, "close"),
        "change": model("One change: old lines, new lines", change, {"a change": "try", "more to see": "change", "nothing more": "change", "a test is meant": "which", "the check is wrong": "new_check", "nothing": "left"}, most + 10, "save_or_not"),
        "try": app("Put it in, run the check and the tests, take it off again", try_it, {"right": "all_there", "written": "show_how", "breaks others": "which", "the same": "left", "further": "left", "bad check": "show_how", "changed outside": "left", "not allowed": "close", "in the way": "close"}, most + 4, "save_or_not"),
        "which": model("Is the test wrong, or the program?", which_is_wrong, {"the program": "left", "the test": "left"}, 4, "left"),
        "new_check": app("Another check is needed", new_check, {"ok": "show_how"}, 3, "left"),
        "doubt": model("Is the check right, before the program is changed again?", doubt, {"the check": "new_check", "the program": "left"}, 3, "left"),
        "left": app("Any changes left?", left, {"is the check right": "doubt", "yes": "change", "somewhere else": "where", "no more": "save_or_not"}, most + 12, "save_or_not"),
        "all_there": model("Is everything there that you asked for?", all_there, {"all": "keep_test", "something is missing": "show_how", "the next test": "see"}, 6, "keep_test"),
        "keep_test": app("Keep the check as a test of the project", keep_test, {"ok": "save"}, 1, "save"),
        "save_or_not": app("Is a part of it proved?", lambda s: ("yes" if s.d.get("good") else "no", ""), {"yes": "save", "no": "close"}, 1, "close"),
        "save": app("Save it", save, {"ok": "close", "failed": "mend_save", "not allowed": "close"}, 2, "close"),
        "mend_save": call("Find out why it can not be saved", "use_tool@v2", held_file, five, 1, "close"),
        "close": app("Say what was changed and how it was seen", close, {"ok": END}, 1, END),
    })


def given_once(s):
    """The caller's command counts once; after that the check stands, or the model is asked."""
    if s.d.get("check"):
        return "had", ""
    return given(s) if not s.d.get("given") and not s.d.update(given=True) else ("no", "")
