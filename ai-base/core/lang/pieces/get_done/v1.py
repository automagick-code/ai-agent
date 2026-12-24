"""GET IT DONE: something must be different afterwards. Get, make, change, fix and send are one piece: the app looks how it is now, and takes the branch from what it SEES.
    not there, from outside  -> which one (unless named), your yes, get it     not there, ours -> its parts, each until its own check is right
    there and working        -> what must change, what must stay the same      there and broken -> see it fail first, then until it works
    already as wanted        -> says so
Every branch then goes the same way: a list of parts, each with its own check, each through GET IT RIGHT; and at the end all checks once more.
args: thing, about; from a detour also missing (what to get) or broken (what to repair) and line"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from ... import checks, peek, places
from ...ask import N, RAW, B, T, l, o, one
from ...engine import END, OUTCOMES, Loop, app, call, load, model
from ..get_right.v1 import files as shown_files
from ..get_right.v1 import folder

NAME, WHAT = "get_done", "Makes something different: gets, makes, changes or repairs it, and proves it"
WHY = "Draft 3: one piece, the branch comes from what the app sees"
BRANCH = {"get": "get it", "make": "make it", "change": "change it", "fix": "fix it", "already": "nothing to do"}
PARTS = 6
LATE = False                                           # v4: no list of parts and no checks before the work; the result is looked at, and the check is made from it
THINK = {"fault", "parts", "complete"}                 # the questions it thinks about first


def target(s):
    """What is it about? Only names and words; whether it is there the app sees by itself."""
    a = s.args
    if a.get("missing"):
        s.d["target"] = {"is": "program", "names": [_plain(a["missing"])], "from_outside": True, "broken": "", "named": True}
        return "ok", a["missing"]
    if a.get("broken"):
        s.d["target"] = {"is": "other", "names": [], "from_outside": False, "broken": f"{a['broken']} {a.get('line') or ''}".strip(), "named": True}
        return "ok", a["broken"]
    got = s.ask([f"The user wants: {a['thing']}", *(f"His rule: {r}" for r in s.job.d["rules"]), f"It is about: {a.get('about') or 'files'}", *folder(s), "",
                 "- is: what it is about. - names: the exact names or paths of the files, folders or programs this will change, create or bring here (paths relative to the folder; a program by the name he gives, also when he is not sure of it); [] when he names none and none above fits.",
                 "- comes: \"from outside\" = he wants to have a program, package or file that others made (get, install, download, he needs a program for something); \"made here\" = it is made new for him; \"is here\" = something that is here already must become different or work again.",
                 "- named: true when he says which one, also when he is not quite sure of the name.",
                 "- broken: when he says that something fails, crashes, is slow, wrong or gone: what exactly goes wrong, in his words; else \"\"."],
                o(**{"is": one("file", "folder", "code", "program", "setting", "other")}, names=l(RAW, 6), comes=one("from outside", "made here", "is here"), named=B, broken=T))
    s.d["target"] = {"is": got.get("is") or "other", "names": [m.strip() for n in got.get("names") or [] for m in (re.split(r",\s+", n) if "." in n else [n]) if m.strip()], "from_outside": got.get("comes") == "from outside", "named": bool(got.get("named")), "broken": got.get("broken") or ""}
    if s.d["target"]["from_outside"] and not s.d["target"]["names"] and (said := called(a["thing"])):
        s.d["target"].update(names=[said], named=True)
    return "ok", str(s.d["target"])[:200]


def called(thing: str) -> str:
    """The name he gives a program: "it was called soundtext", "get the soundtext program". """
    m = re.search(r"\b(?:called|named|name is|heißt)\s+[\"']?([\w.+-]{2,40})", thing, re.I) or re.search(r"\b(?:get|install|download|need)\s+(?:me\s+)?(?:the\s+)?(?:(?:program|app|tool|package)\s+)?[\"']?([\w.+-]{2,40})[\"']?(?:\s+(?:program|app|tool|package)\b|\s*[.!]?$|\s+(?:for me|please|on this)\b)", thing, re.I)
    name = (m[1] if m else "").strip(".")
    return "" if not name or name.lower() in _NO_NAME else name


_NO_NAME = set("a an the it that this one some any me my program app tool package software thing free good best new small little right same other something anything them these those image photo pdf music video text file files".split())


def _plain(what: str) -> str:
    return re.sub(r"^the (?:program|Python package|Node package|file) ", "", str(what)).strip()


def see(s):
    """The app looks. This, and not the model's word, says which way it goes."""
    t, there, gone = s.d["target"], [], []
    for n in t["names"]:
        p = Path(n) if Path(n).is_absolute() or not s.job.root else s.job.root / n
        if p.exists():
            there.append(n)
            if p.is_file():
                s.d.setdefault("shown", []).append(n)
        elif t["is"] == "program" and checks.installed(s.job, n):
            there.append(n)
        else:
            gone.append(n)
    s.d["there"], s.d["gone"] = there, gone
    s.d.setdefault("shown", []).extend(readme(s))
    s.d["shown"] = [*(x for x in small_folder(s) if x not in s.d["shown"]), *s.d["shown"]]
    if lost(s, t, there, gone):
        s.d["branch"] = "change"
        return "not here", f"{', '.join(gone)} is not in {s.job.root}"
    if t["broken"]:
        way = "fix"
    elif t["from_outside"] and not (gone and all(re.search(r"\.(?:txt|md|csv|json|html?|docx?|xlsx?|pdf|py|js|ics|svg|png|zip|log|ini|ya?ml)$", n, re.I) for n in gone) and not re.search(r"\b(?:download|install|fetch|get|need)\b", s.args["thing"], re.I)):      # 12-23: a shopping.txt that he wants to have written does not come from outside
        way = "already" if there and not gone else "get"
    elif there or not gone and t["is"] == "code" and folder(s):
        way = "change"
    else:
        way = "make"
    s.d["branch"] = way
    s.job.say(f"Get it done: {BRANCH[way]}")
    return way, f"there: {', '.join(there) or 'nothing'}; not there: {', '.join(gone) or 'nothing'}"


_NEW = re.compile(r"\b(?:make|create|write|new|generate|build|save|into|as|called|named|put|export|convert|turn|copy|download|get)\b", re.I)


def lost(s, t: dict, there: list, gone: list) -> bool:
    """He speaks of a file that is not here, and not of one that is to be made. (12-23: "in report.docx change the title": it tried to make a report.docx of its own.)"""
    said = [n for n in gone if re.search(r"\.\w{1,5}$", n) and Path(n).name.lower() in s.args["thing"].lower()]
    return bool(said) and len(said) == len(gone) and not there and not t["from_outside"] and bool(s.job.root) and not _NEW.search(re.sub(r"[\w-]+\.\w{1,5}\b", " ", s.args["thing"]))


def where(s):
    """Only he knows where it is."""
    gone, here = s.d["gone"], [p.name for p in sorted(s.job.root.iterdir()) if not p.name.startswith((".", "_"))][:15]
    names = ", ".join(Path(n).name for n in gone)
    near = [p for n in gone for p in s.job.root.rglob("*") if p.is_file() and (p.name.lower() == Path(n).name.lower() or difflib.SequenceMatcher(None, p.name.lower(), Path(n).name.lower()).ratio() > .8)][:4]
    said = s.ask_user(f"I can not find {names} in {s.job.root}. " + (f"Do you mean {' or '.join(p.relative_to(s.job.root).as_posix() for p in near)}? " if near else f"There is: {', '.join(here) or 'nothing'}. ") + "Which file is it, or where is it?", [*(p.relative_to(s.job.root).as_posix() for p in near), "leave it"], "user")
    new = said.strip().strip("\"' .")
    if near and re.match(r"^\W*(?:yes|yeah|ok|right|ja)\b", new, re.I):
        new = near[0].relative_to(s.job.root).as_posix()
    spot = next((x for x in [new, *re.findall(r"[A-Za-z]:[\\/][^\"<>|?*]+?\.\w{1,5}|[\w./\\-]+\.\w{1,5}", new)] if x and len(x) < 250 and (Path(x) if Path(x).is_absolute() else s.job.root / x).exists()), "")
    if spot and not s.d.get("found_it"):
        s.d["found_it"] = True
        s.d["target"]["names"] = [spot]
        s.args["thing"] += f" (the file is {spot})"
        return "found", spot
    s.d["said_no"] = f"{names} is not in {s.job.root}" + (f" (there is: {', '.join(here)})" if here else "") + ", so nothing was changed"
    return "not here", s.d["said_no"]


def small_folder(s, most: int = 22000) -> list[str]:
    """A small folder is shown whole: looking around in it costs more than reading it."""
    from ....workplan import moves
    if not s.job.root or not s.job.root.is_dir():
        return []
    files, data = [p for p in moves.files(s.job.root) if p.stat().st_size], peek.data_files(s.job.root)
    return [p.relative_to(s.job.root).as_posix() for p in [*data, *files]] if len(files) + len(data) <= 30 and sum(p.stat().st_size for p in files) + sum(len(peek.text(p)) for p in data) <= most else []


def readme(s) -> list[str]:
    """What the folder says about itself is always read: how things are done here."""
    if not s.job.root or not s.job.root.is_dir():
        return []
    return [p.name for p in sorted(s.job.root.iterdir()) if p.is_file() and re.match(r"(?:readme|agents|how.?to|install)\b", p.stem, re.I) and p.stat().st_size < 9000][:2]


def which_known(s):
    """Is it clear which one he wants?"""
    t = s.d["target"]
    if t["named"] and t["names"]:
        s.d["getting"] = t["names"]
        return "named", ", ".join(t["names"])
    return "open", s.args["thing"]


def chosen(s, out) -> None:
    if out["is"] == "done":
        s.d["getting"], s.d["yes"] = [out["result"]], bool(out["decision"].get("asked"))      # he picked it: that is his yes
        s.d["target"]["names"] = [out["result"]]
    elif out.get("said_no"):
        s.d["said_no"] = out["why"]
    else:
        s.d["why"] = out.get("why") or out.get("what") or ""


def may_get(s):
    """Something from outside comes only with his yes."""
    if s.d.get("said_no"):
        return "no", s.d["said_no"]
    if s.d.get("yes") or not s.d.get("getting"):
        return ("yes", "he chose it") if s.d.get("getting") else ("nothing chosen", s.d.get("why") or "")
    what = ", ".join(s.d["getting"])
    from ..use_tool.v1 import yes
    said = s.ask_user(f"May I get and install {what}?" + (f"\nIt is needed for: {s.job.d['wish']}" if s.args.get("missing") else ""), ["yes", "no"], "yes")
    if yes(said):
        return "yes", said
    s.d["said_no"] = f"you did not want {what}"
    return "no", said


ROW = o(goal=T, check=checks.SHAPE)


def fault(s):
    """Broken: first the way to see it fail, exactly as the user met it. The same check is what it must pass afterwards."""
    t = s.d["target"]
    if s.args.get("check"):                           # a detour: whoever sent us has a check that shows the trouble
        s.d.update(parts=[{"goal": s.args["thing"], "check": s.args["check"]}], stays=[], n=-1)
        return "ok", checks.words(s.args["check"])
    tests = checks.tests_of(s.job.root)
    if tests and re.search(r"\btests?\b", f"{s.args['thing']} {t['broken']}", re.I) and checks.run(s, tests)[0] == "wrong":
        s.d.update(parts=[{"goal": s.args["thing"], "check": tests}], stays=[], n=-1)       # he speaks of the tests, and they do fail: nothing to ask
        return "ok", checks.words(tests)
    passing = []

    def ok(g) -> str:
        c = g.get("check") or {}
        wrong = checks.wrong_with(c) or ("run something that shows the fault: that a file is there shows nothing" if c.get("how") == "file" else "a program must show the fault, not the user" if c.get("how") == "user" else "")
        if re.search(r"\b(?:raises|crashes|fails|gives an error)\b", c.get("says") or "", re.I) and not re.search(r"\b(?:no longer|not|without|never|no)\b", c["says"], re.I):
            c["says"] = g.get("goal") or "it works again"        # only the sentence describes the fault; a check that holds the fault itself passes now and is refused below (12-23: three thinks, 71 s, for one sentence)
        wrong = wrong or checks.invented(s, c)
        if wrong:
            return wrong
        state, said, _n = checks.run(s, c)
        if state == "right":
            passing.append(g)
            return f"this passes now, so it does not show the fault. It said: {said[:300]}"
        return f"this check does not work: {said[:400]}" if state == "broken" else ""
    got = s.ask([f"The user wants: {s.job.d['wish']}", *([f"Now: {s.args['thing']}"] if s.args["thing"] != s.job.d["wish"] else []), *(f"His rule: {r}" for r in s.job.d["rules"]), *(f"- {n}" for n in s.tray["notes"][-6:]), *folder(s), *shown_files(s, 24000), "",
                 f"Something is wrong: {t['broken']}", *([f"This project has tests: {tests['command']}"] if tests else []), "",
                 "How can the app see this fault, exactly as the user met it? One check that fails now because of just that, and passes when it works again. He speaks of a program: start that very program as he does. "
                 "He describes what goes wrong: do that in a few lines of Python with the project's code and assert how it should be.", checks.HOW,
                 "- goal: what works again when it is repaired, in one sentence, as the user sees it.",
                 "- also: what else he asked for besides the repair (a test for it, a note about it), each with goal and check; [] when he only wants it to work."], o(goal=T, check=checks.SHAPE, also=l(ROW, 3)), think="fault" in load(NAME, s.job.use).THINK, ok=ok, tokens=6000)
    got = got or (passing[-1] if passing else {})     # it can not be made to fail: then that is what he is told
    s.d["parts"] = [{"goal": f"{s.args['thing']}\n(That is: {got['goal']})" if got.get("goal") else s.args["thing"], "check": got.get("check")}]
    s.d["parts"] += [{"goal": r["goal"], "check": r.get("check") if not checks.wrong_with(r.get("check") or {}) else None} for r in got.get("also") or [] if r.get("goal")]
    s.d["stays"], s.d["n"] = [], -1
    return "ok", checks.words(got["check"]) if got.get("check") else "no check came"


def parts(s):
    """The list of parts, each with its own check."""
    t, way = s.d["target"], s.d["branch"]
    if way == "get":                                  # nothing to think up: it is here, and the app sees that itself
        names = [s.args["missing"]] if s.args.get("missing") else s.d["getting"]
        s.d.update(parts=[{"goal": f"{n} is on this computer and can be used" + (f" (in the folder {s.job.root}, or for the whole computer)" if "package" in n else ""), "check": checks.of_program(n)} for n in names], stays=[], n=-1)
        return "ok", "; ".join(r["goal"] for r in s.d["parts"])
    if load(NAME, s.job.use).LATE:
        s.d.update(parts=[{"goal": s.args["thing"], "check": None}], stays=[], n=-1)
        return "ok", "all of it, and then a look at what came out"
    intro = {"make": "It is not there yet and must be made.",
             "change": f"It is there ({', '.join(s.d['there']) or 'the project in the folder'}) and works. It must become different."}[way]
    most = 1 if way == "make" and len(t["names"]) == 1 and not s.d["there"] else PARTS       # one new file is one part

    def ok(g) -> str:
        rows = g.get("parts") or []
        bad = [checks.wrong_with(r.get("check") or {}) or ("that a file or folder is there does not show that it is right: run it, or look in python at what is in it, all of it" if r["check"]["how"] == "file" and not r["check"].get("has") else "") for r in rows if r.get("goal")]
        wrong = next((b for b in bad if b), "") if rows and (all(bad) or not s.d.get("told_so") and any("that a file or folder is there" in b for b in bad)) else "" if rows else "there is no part"
        if wrong or s.d.get("told_so"):
            return wrong
        early = [r["goal"] for r, b in zip(rows, bad) if not b and r["check"]["how"] != "user" and checks.run(s, r["check"])[0] == "right"]
        s.d["told_so"] = True                         # said once; what then still passes is looked at in the next step
        return (f"the check passes now already, before anything was done, so it shows nothing for: {'; '.join(early)[:400]}. Let it look for exactly what will be new there (the new name, the new text, the new behaviour), "
                "or leave the part out when it is really so already") if early else ""
    got = s.ask([f"The user wants: {s.job.d['wish']}", *([f"Now: {s.args['thing']}"] if s.args["thing"] != s.job.d["wish"] else []), *(f"His rule: {r}" for r in s.job.d["rules"]), *(f"- {n}" for n in s.tray["notes"][-6:]), *(f"Known: {f['text']}" for f in s.tray["facts"][-15:]), *folder(s), *shown_files(s, 24000), "", intro, "",
                 f"Split it into parts that can be done and checked one after the other, 1 to {most}. ONE part is right for one plain thing, also when it is done to many files; a new part only for what can be right by itself. "
                 "A part is a piece of the RESULT the user asked for, as he will find it. That a program or tool works is no part, and looking, planning, checking and telling are no parts. What is only needed on the way (a package, a folder, a list) is no part: it is dealt with when it comes up.",
                 "- goal: what is so when this part is done, complete with names, figures and conditions from the user's words: whoever does it sees only this line. - check: how the app sees that exactly this part is right.", checks.HOW,
                 "- The check looks at the real result (the user's real files, all of them), not at an example made up for it, and uses only names that stand above or in the goal.",
                 "- The check must fail now and pass only when the part is done.",
                 "- stays: up to 2 checks for what works now and must still work afterwards (the tests that pass now, the program still starts); [] when there is nothing like that."], o(parts=l(ROW, most, 1), stays=l(checks.SHAPE, 2)), think="parts" in load(NAME, s.job.use).THINK, ok=ok, tokens=7000)
    rows = [{"goal": r["goal"], "check": r.get("check") if r.get("check") and not checks.wrong_with(r["check"]) else None} for r in got.get("parts") or [] if r.get("goal")]
    if len(rows) == 1:                                # one part is the whole job: his own words go along
        rows[0]["goal"] = f"{s.args['thing']}\n(That is: {rows[0]['goal']})"
    s.d["parts"] = rows or [{"goal": s.args["thing"], "check": None}]
    s.d["stays"] = [c for c in got.get("stays") or [] if not checks.wrong_with(c) and c["how"] != "user"] if way in ("change", "fix") else []
    s.d["n"] = -1
    return "ok", "; ".join(r["goal"] for r in s.d["parts"])


def stays(s):
    """What must stay the same is only what is so now, and a part that is right already is no part: the app runs these checks once before anything is touched."""
    if len(s.d["parts"]) > 1 and s.d["branch"] != "get":
        now = {i: checks.run(s, r["check"])[0] for i, r in enumerate(s.d["parts"], 1) if r["check"] and r["check"]["how"] != "user"}
        passing = [i for i, state in now.items() if state == "right"]
        for i, r in enumerate(s.d["parts"], 1):       # seen failing before anything was done: when it passes later, it was done along with another part
            r["failed"] = now.get(i) == "wrong"
        if passing:                                   # their check says right: is it so, or does the check prove nothing? (12-23: "with a test for it" was dropped, because the old tests passed)
            got = s.ask([f"The user wants: {s.job.d['wish']}", *folder(s), *shown_files(s, 24000), "", "Nothing was done yet. Parts of the job:", *(f"{i}. {r['goal']}" for i, r in enumerate(s.d["parts"], 1)), "",
                         f"- to_do: which of the numbers {', '.join(map(str, passing))} are NOT so yet, looking at the files above? What only says that everything still works, or is so already, is left out."], o(to_do=l(N, PARTS)))
            to_do = set(got.get("to_do") or []) if got else set(passing)
            s.d["parts"] = [{**r, "check": None} if i in passing else r for i, r in enumerate(s.d["parts"], 1) if i not in passing or i in to_do] or s.d["parts"][-1:]
    tests = checks.tests_of(s.job.root) if s.d["branch"] in ("fix", "change", "make") else None
    if tests:                                         # the app's own way to run them, in place of the model's
        s.d["stays"] = [*(c for c in s.d.get("stays") or [] if "unittest" not in (c.get("command") or "")), tests]
    s.d["keep"] = [c for c in s.d.get("stays") or [] if checks.run(s, c)[0] == "right"]
    return "ok", "; ".join(checks.words(c) for c in s.d["keep"]) or "nothing to watch"


def next_part(s):
    s.d["n"] += 1
    if s.d.get("said_no"):
        return "all done", s.d["said_no"]
    if s.d["n"] < len(s.d["parts"]):
        s.job.say(f"{BRANCH[s.d['branch']].capitalize()}: {s.d['parts'][s.d['n']]['goal'][:90]}")
        return "a part", s.d["parts"][s.d["n"]]["goal"]
    return "all done", ""


def give(s) -> dict:
    row = s.d["parts"][s.d["n"]]
    return {"goal": row["goal"], "check": row["check"], "keep": s.d["keep"], "failed": bool(row.get("failed")), "late": load(NAME, s.job.use).LATE and not row["check"] and s.d["branch"] in ("make", "change"), "before": (s.d.get("changes") or [])[-8:], "broken": s.d["branch"] == "fix" and s.d["n"] == 0 and not s.d.get("again"), "shown": s.d.get("shown", []), "no_taste": s.d["branch"] in ("fix", "get"), "seen": s.args.get("line") or "", "gone": s.args.get("gone") if s.args.get("check") and row["check"] == s.args["check"] else ""}


def took(s, out) -> None:
    row = s.d["parts"][s.d["n"]]
    c = out.get("check")
    if out.get("tell") and out["tell"] not in s.d.setdefault("tells", []):
        s.d["tells"].append(out["tell"])
    s.d["looked"] = bool(out.get("looked")) and s.d.get("looked", True)
    s.tray["did"].append({"what": row["goal"], "ok": out["is"] == "done", "proof": out.get("proof") or "", "why": out.get("why") or out.get("so") or out.get("what") or "", "part": s.path, "how": [] if out.get("already") else (out.get("changes") or [])[-8:]})
    s.d["changes"] = [*s.d.get("changes", []), *(out.get("changes") or [])]
    s.d["shown"] = list(dict.fromkeys([*s.d.get("shown", []), *(out.get("files") or [])]))
    s.d["files"] = list(dict.fromkeys([*s.d.get("files", []), *(out.get("files") or [])]))
    if out["is"] == "done" and c and c.get("how") != "user" and not any(checks.same(c, k) for k in s.d["keep"]):
        s.d["keep"].append(c)
    if out["is"] == "other":
        s.d["other"] = {"believed": out.get("believed") or row["goal"], "so": out.get("so") or out.get("why") or ""}
    if out.get("said_no"):
        s.d["said_no"] = out.get("why") or "you said no"


def belief(s):
    """The job is not what it seemed. The app looks once more with what it knows now; a second time it says so."""
    x = s.d["other"]
    s.tray["did"].pop()
    s.tray["notes"].append(f"Not so: {x['believed'][:200]}. It is: {x['so'][:400]}")
    if s.d.get("again"):
        return "say so", x["so"]
    s.d["again"] = True
    got = s.ask([f"The user wants: {s.job.d['wish']}", f"It was believed: {x['believed']}", f"But it is so: {x['so'][:800]}", *folder(s), *shown_files(s, 14000), "",
                 "- go_on: true when the user's wish can still be done in another way that you can name now (how to see the fault, what really must change); false when he must be told first, because what he wants rests on something that is not so.",
                 "- goal: what is so when it is done. - why: in one sentence for him."], o(go_on=B, goal=T, why=T), think=True)
    if got.get("go_on") and got.get("goal"):
        s.d["parts"], s.d["n"] = [{"goal": got["goal"], "check": None}], -1
        return "another way", got["goal"]
    s.d["other"]["say"] = got.get("why") or ""
    return "say so", got.get("why") or x["so"]


def whole(s):
    """All checks once more, together: a later part may have broken an earlier one."""
    made = [f for f in s.d.get("files") or [] if re.search(r"(?:^|[\\/])(?:test_\w+|\w+_test)\.py$", str(f), re.I)]
    tests = checks.tests_of(s.job.root) if made and s.job.box else None
    if tests and not any(checks.same(tests, c) or (c.get("command") or "").startswith("python -m unittest") for c in s.d.get("keep") or []):      # it wrote tests: they are run, whatever it says about them (12-23: "the test file runs clean", and it did not)
        s.d.setdefault("keep", []).append(tests)
        state, said, _n = checks.run(s, tests)
        if state == "wrong" and not s.d.get("mended"):
            s.d["mended"] = True
            s.d["parts"].append({"goal": "the new tests pass, and they really test it (a test never waits for somebody to type)", "check": tests})
            s.d["n"] = len(s.d["parts"]) - 2
            return "one is not", said[:300]
    bad = [(c, said) for c in s.d.get("keep") or [] if c["how"] != "user" for state, said, _n in [checks.run(s, c)] if state == "wrong"] if s.d.get("changes") and len(s.d.get("keep") or []) > 1 else []
    if not bad:
        return "all right", f"{len(s.d.get('keep') or [])} checks"
    if s.d.get("mended"):
        s.d.setdefault("left", []).extend(f"{checks.plain(c)}: {said[:200]}" for c, said in bad)
        return "leave it", "; ".join(s.d["left"])
    s.d["mended"] = True
    s.d["parts"].append({"goal": f"{checks.words(bad[0][0])} is right again, and everything else stays as it is", "check": bad[0][0]})
    s.d["keep"] = [c for c in s.d["keep"] if c is not bad[0][0]]
    s.d["n"] = len(s.d["parts"]) - 2
    return "one is not", checks.words(bad[0][0])


def complete(s):
    """The last look, at every job: is everything there that he asked for? The checks were made before the work and can have been too easy (12-23: "all pages of the site": one page, the folder was there, "done")."""
    done = [x for x in s.tray["did"] if x.get("part") == s.path]
    if s.d.get("said_no") or s.args.get("missing") or s.args.get("check") or s.d.get("looked") or not done or not all(x["ok"] for x in done):
        return "all there", ""                        # a detour is looked at by whoever sent it; what failed is told anyway
    if s.d["branch"] == "fix" and len(done) == 1 and load(NAME, s.job.use).LATE and not re.search(r"\b(?:and|also|both|then|with an?|plus)\b|[.;!?]\s+\w", s.args["thing"], re.I):
        return "all there", "one fault, seen failing before and working now"
    got = s.ask([f"The user asked: {s.args['thing']}", *(f"His rule: {r}" for r in s.job.d["rules"]), "", "This was done:", *(f"- {x['what'].splitlines()[0][:300]}" + "".join(f"\n  - {h}" for h in x.get("how") or []) for x in done), "",
                 *(["Just run by the app, all of it right (count these as there):", *(f"- {checks.plain(c)}" for c in s.d.get("keep") or [] if c["how"] != "user"), ""] if s.d.get("keep") else []), "How it is now:", *folder(s), *shown_files(s, 20000), "",
                 "Go through what he asked for, one thing after the other, with every number and condition (all of them, not longer than, with a test, do not touch).",
                 "- things: each thing he asked for; there = is it really so, as far as the names and texts above show; seen = the file, the line or the count that shows it; for what can not be seen above: there = true, seen = \"not visible\".",
                 "- missing: what still has to be done, as one complete sentence with the names and figures, or \"\" when nothing is missing."], o(things=l(o(what=T, there=B, seen=T), 8, 1), missing=T), think="complete" in load(NAME, s.job.use).THINK)
    tested = any("test" in (c.get("command") or "") for c in s.d.get("keep") or [])
    lost = [x["what"] for x in got.get("things") or [] if x.get("there") is False and x.get("what") and not (tested and re.search(r"\btests?\b.{0,20}\bpass", x["what"], re.I))]      # the app ran them a moment ago
    if not lost or not (got.get("missing") or "").strip():      # "there: false" for the trouble itself, which is gone (12-23)
        return "all there", f"{len(got.get('things') or [])} things looked at"
    if s.d.get("completed"):
        s.d["left"] = [*s.d.get("left", []), *lost]
        return "leave it", "; ".join(lost)
    s.d["completed"] = True
    s.d["parts"].append({"goal": f"{'; '.join(lost)}\n(It belongs to this wish: {s.args['thing'][:600]})", "check": None})
    s.d["n"] = len(s.d["parts"]) - 2
    return "something is missing", "; ".join(lost)


def tell(s) -> dict:
    b, other = s.d.get("branch"), s.d.get("other")
    mine = [x for x in s.tray["did"] if x.get("part") == s.path]
    if b == "already":
        head = f"Nothing to do: {', '.join(s.d['there'])} is there already."
    elif other and not mine:
        head = ("I changed nothing." if not s.d.get("changes") else "Not finished; the changes below still stand.") + f" You thought: {other['believed']}. It is: {other['so'][:300]}" + (f"\n{other['say']}" if other.get("say") else "")
    elif s.d.get("said_no"):
        head = f"Stopped: {s.d['said_no']}."
    else:
        head = ""
    return {"kind": "report", "tells": s.d.get("tells") or [], "plain": bool(s.d.get("looked")) and b in ("make", "change"), "part": s.path, "head": head, "files": s.d.get("files") or [], "open": s.d.get("left") or ([s.d["cut"]] if s.d.get("cut") else [])}


def close(s):
    d = s.d
    mine = [x for x in s.tray["did"] if x.get("part") == s.path]
    good = [x for x in mine if x["ok"]]
    text = (d.get("told") or {}).get("text") or "It could not be finished."
    more = {"text": text, "branch": d.get("branch"), "changes": d.get("changes") or [], "row": f"Get it done: {BRANCH.get(d.get('branch'), 'look at it')} ({s.args['thing'][:80]})"}
    if d.get("branch") == "already":
        s.end("done", result=text[:200], **more)
    elif d.get("said_no"):
        s.end("impossible", why=d["said_no"], said_no=True, **more)
    elif d.get("other") and not mine:
        s.end("other", why=d["other"]["so"], believed=d["other"]["believed"], so=d["other"]["so"], **more)
    elif good and len(good) == len(mine) and not d.get("left") and not d.get("cut"):
        s.end("done", result="; ".join(x["what"] for x in good)[:400], **more)
    elif good or d.get("changes"):
        s.end("partly", result="; ".join(x["what"] for x in good)[:400], why="; ".join(x["why"] for x in mine if not x["ok"])[:500] or "; ".join(d.get("left") or []) or d.get("cut") or "", **more)
    else:
        s.end("impossible", why="; ".join(x["why"] for x in mine if not x["ok"])[:500] or d.get("why") or d.get("cut") or "nothing could be done", **more)
    return "ok", s.out["is"]


def table() -> Loop:
    go = {"get": "which", "make": "parts", "change": "parts", "fix": "fault", "already": "tell", "not here": "where"}
    return Loop(NAME, "Get it done", WHAT, "target", "close", PARTS, {
        "target": model("Which files, folders or programs is it about?", target, {"ok": "see"}, 1, "see"),
        "see": app("Looks how it is now, and takes the branch from that", see, go, 2, "parts"),
        "where": app("The file you speak of is not here: which one is it?", where, {"found": "see", "not here": "tell"}, 1, "tell", uses="A question to you"),
        "which": app("Is it clear which one?", which_known, {"named": "may", "open": "choose"}, 1, "choose"),
        "choose": call("Picks one, and you decide", "choose", lambda s: {"thing": s.args["thing"], "wish": s.job.d["wish"], "matters": True, "places": places.of("web")}, {o_: "may" for o_ in OUTCOMES}, 1, "may", take=chosen),
        "may": app("Something from outside: only with your yes", may_get, {"yes": "parts", "no": "tell", "nothing chosen": "tell"}, 1, "tell", uses="A question to you"),
        "parts": model("Which parts does it have, and how does the app see that each one is right?", parts, {"ok": "stays"}, 1, "tell"),
        "fault": model("How can it be seen failing, just as you met it?", fault, {"ok": "stays"}, 1, "parts"),
        "stays": app("What works now and must stay so?", stays, {"ok": "next"}, 1, "next", uses="The checks, before anything is touched"),
        "next": app("The next part", next_part, {"a part": "right", "all done": "whole"}, PARTS + 4, "whole"),
        "right": call("Works on it until its check is right", "get_right", give, {"done": "next", "partly": "next", "need": "next", "other": "belief", "impossible": "next"}, PARTS + 3, "whole", take=took),
        "belief": model("It is not what it seemed. Is there another way?", belief, {"another way": "next", "say so": "tell"}, 2, "tell"),
        "whole": app("Runs all checks once more, together", whole, {"all right": "complete", "one is not": "next", "leave it": "tell"}, 4, "tell"),
        "complete": model("The last look: is everything there that you asked for?", complete, {"all there": "tell", "something is missing": "next", "leave it": "tell"}, 2, "tell"),
        "tell": call("Says what was done, from what really ran", "tell", tell, {o_: "close" for o_ in OUTCOMES}, 1, "close", take=lambda s, out: s.d.update(told=out)),
        "close": app("Notes how it ended", close, {"ok": END}, 1, END),
    })
