"""READY LOOPS for common jobs: the steps are fixed, the model only fills in the blanks, in one short question. Each says when it fits, what is found out first, what its steps are, how the APP sees at the end that it is right, and what helps when a step fails.
"none fits" is always possible: then the plan is made freely. One file after the other is the work of each@v1; sorting files is done by one small program of the app (SORT), which takes the rule, so a saved workflow can do it again with new files."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from ..deepweb import pages
from . import clock, finders, peek, tools
from . import planning as p
from .ask import B, T, l, o, one

NONE = "none fits"
READY = {
    "sort files": "files are sorted into folders, tidied up, or files that are there twice are taken out",
    "many files": "the same is done to each of several files: converted, translated, one thing replaced in all of them",
    "write a document": "a letter, an invitation, a list, a report is written out of what stands in his files or in his message",
    "compare": "several things are compared, and he wants to know which one is best",
    "install": "a program is got and set up on this computer (\"i need the program X\")",
    "pc trouble": "something on this computer does not work or is slow (not a program of his own code)",
    "watch": "something is looked at again and again, and he is told when it is so",
}
FIRST = {                                             # what is found out before the blanks are filled in: (question, where)
    "install": [("How is the program for this installed on this computer, with which command: {goal}?", "files or web")],
    "pc trouble": [("What does this computer say about it (its state, what is full, what runs, which errors): {goal}?", "this computer"), ("What usually causes this on Windows, and how is it put right: {goal}?", "web")],
}
HELPS = {
    "sort files": "A file that is open in another program can not be moved: leave it out and say so.",
    "many files": "The files that worked stay as they are; only the ones that failed are done again.",
    "write a document": "What stands nowhere in his files is asked, never made up.",
    "compare": "When something about one of them can not be found, it says \"not known\" there.",
    "install": "Another source (its own web page, winget, the shop that his notes name), or the version that needs no installing.",
    "pc trouble": "The next cause on the list; one change at a time, and look after each.",
    "watch": "When it can not be put on the clock, he is told how he can look himself.",
}
_t = lambda n: {"type": "string", "maxLength": n}     # noqa: E731
BY = ("groups", "year in the name", "month in the name", "year of the file", "kind of file")
WHERE = one("his files", "web")


def also() -> dict:
    return l(o(what=_t(300), how=one("do", "output", "find out", "ask"), seen_by=_t(150)), 3)


ALSO = "- also: what he wants besides and this does not do, as steps; mostly []."
FORMS = {
    "sort files": (lambda: o(fits=B, folder=_t(200), sort=B, by=one(*BY), groups=l(o(to=_t(120), files=l(_t(120), 40)), 20), leave=l(_t(120), 20), copies=B, also=also()),
                   ["- folder: the folder whose files are meant, \".\" = this one.", "- sort: true when the files go into folders. by: the app reads the year or the kind itself and makes a folder for each; \"groups\" = you say which files go where.",
                    "- groups: only for \"groups\": to = the folder, files = names or patterns with * (*.pdf). [] otherwise.", "- leave: files and folders that stay untouched.", "- copies: true when files that are there twice shall be taken out (the app compares what is in them, one of each stays)."]),
    "many files": (lambda: o(fits=B, files=l(_t(150), 40, 1), way=one("program", "text", "replace"), command=_t(300), change=_t(500), replace=l(o(old=_t(200), new=_t(200)), 6), to=_t(120), ending=_t(12), leave=l(_t(120), 20), also=also()),
                   ["- files: names or patterns with * (memos/*.memo).", "- way: program = a program on this computer does it, one file per call. text = you write the new text of each file yourself, one after the other (translate, shorten, take the text out). replace = the app replaces one text by another, exactly.",
                    "- command: for program: the call with {in} and {out}, for example: convert {in} {out}; else \"\".", "- change: for text: what is done to each file, in one sentence; else \"\".", "- replace: for replace: old exactly as it stands in the files, with so much around it that nothing else is hit; else [].",
                    "- to: the folder for the new files, \"\" = the files themselves are changed. ending: of the new files (txt), \"\" = as before.", "- leave: files that stay untouched."]),
    "write a document": (lambda: o(fits=B, documents=l(o(file=_t(120), what=_t(400), must=l(_t(120), 12), leave_out=l(_t(80), 6), words={"type": "integer"}), 5, 1), sources=l(_t(150), 10), also=also()),
                         ["- documents: one for each text he wants. file: its name (he gave it, or a fitting one ending in .md or .txt). what: what it is, for whom, in which tone. must: what has to stand in it, as names, days, figures. leave_out: words for what he does not want in it. words: the most words, 0 = he did not say.",
                          "- sources: the files it is written from."]),
    "compare": (lambda: o(fits=B, things=l(_t(80), 8), points=l(_t(80), 8, 1), where=WHERE, sources=l(_t(150), 12), table=_t(120), advice=_t(120), also=also()),
                ["- things: what is compared, by name; [] when it must be found out first which ones there are.", "- points: by what they are compared: what matters to him.", "- where: his files when all about them stands there, else web. sources: these files.",
                 "- table: the file for the table when he wants one, else \"\". advice: the file for the recommendation when he wants one, else \"\" = he reads it in the chat."]),
    "install": (lambda: o(fits=B, program=_t(60), how=_t(300), settings=l(_t(300), 4), also=also()),
                ["- program: the command it is started with afterwards.", "- how: the exact command that installs it, as it was found out; \"\" when it stands nowhere.", "- settings: what has to be set up after that because he said so, one thing each; mostly []."]),
    "pc trouble": (lambda: o(fits=B, cause=_t(300), steps=l(o(what=_t(300), risk=one(*p.RISKS)), 4, 1), see=_t(200)),
                   ["- cause: the most likely one, by what was found out.", "- steps: what is done about it, the harmless and likely one first; each one action on this computer, with exact names and values. What only he can do with his hands begins with \"You:\".", "- see: how he sees that it is right again."]),
    "watch": (lambda: o(fits=B, thing=_t(400)), ["- thing: what is looked at, how often, and what he wants to be told, in one sentence."]),
}


TEXTS = set("txt md rst csv tsv json jsonl xml html htm yaml yml ini cfg conf toml log py js ts css sql ps1 bat cmd sh srt vtt tex eml vcf ics rtf docx xlsx odt pptx db sqlite".split())


def not_text(path: Path) -> bool:
    """Nobody can read this as it is: signs that stand in no text, or words that are none, in a file of an unknown kind."""
    if path.suffix.lower().strip(".") in TEXTS or not path.is_file():
        return False
    raw = path.read_bytes()[:4000]
    if not raw:
        return False
    if b"\0" in raw or sum(b < 9 or 13 < b < 32 for b in raw) > len(raw) * .01:
        return True
    text = raw.decode("utf-8", "replace")
    words = re.findall(r"\S+", text)
    good = sum(bool(re.fullmatch(r"[(\"'\[$€#*+-]*[^\W_]+(?:[-'.@/:][^\W_]+)*[)\"'\].,;:!?]*", w)) for w in words)
    return good < len(words) * .6


# ---------- files: which are meant ----------
def meant(job, names, leave=(), folder: str = "") -> list[str]:
    """The files these names and patterns mean, without what is to be left alone."""
    out: list[str] = []
    for n in names:
        found = finders.named(job, n, True)
        if not found and folder and folder != ".":
            found = finders.named(job, f"{folder}/{n}", True)
        out += found
    no = {x for n in leave if str(n).strip(" ./") for x in finders.named(job, n, True)}
    return [n for n in dict.fromkeys(out) if n not in no]


def inside(name: str) -> str:
    """A folder of his, below the job's folder. "" = it is not."""
    name = str(name or "").strip().strip("\"'").replace("\\", "/").removeprefix("./").rstrip("/") or "."
    return "" if re.match(r"[A-Za-z]:|[/~]", name) or ".." in name.split("/") or re.search(r"[<>|\"*?:\n]", name) else name


# this very program sorts; the app runs the first half of it itself to show him beforehand what goes where
SORT = r'''import fnmatch, hashlib, json, os, re, sys, time
def goals(root, r):
    top = os.path.normpath(os.path.join(root, r["folder"]))
    keep = [x.lower() for x in r["leave"]]
    left = lambda n: any(fnmatch.fnmatch(n.lower(), k) for k in keep)
    names = sorted(n for n in os.listdir(top) if os.path.isfile(os.path.join(top, n)) and not n.startswith(".") and not left(n))
    gone, seen = [], {}
    if r["copies"]:
        rows = []
        for here, dirs, files in os.walk(top):
            rel = os.path.relpath(here, top).replace(os.sep, "/")
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not left(d) and not left((rel + "/" + d).removeprefix("./")))
            rows += [(rel + "/" + n).removeprefix("./") for n in files if not n.startswith(".") and not left(n)]
        for n in sorted(rows, key=lambda x: (x.count("/"), bool(re.search(r"\(\d+\)|copy|kopie", x, re.I)), len(x), x)):
            path = os.path.join(top, n)
            if not os.path.getsize(path): continue
            with open(path, "rb") as f: mark = hashlib.file_digest(f, "sha256").hexdigest()
            if mark in seen: gone.append((n, seen[mark]))
            else: seen[mark] = n
    out, away = [], {n for n, _ in gone}
    for n in names if r["sort"] else []:
        if n in away: continue
        to, y = "", re.search(r"(?<!\d)((?:19|20)\d\d)[-_. ]?(0[1-9]|1[0-2])?", n)
        if r["by"] == "groups": to = next((g["to"] for g in r["groups"] if any(fnmatch.fnmatch(n.lower(), x.lower()) for x in g["files"])), "")
        elif r["by"] == "year in the name": to = y[1] if y else ""
        elif r["by"] == "month in the name": to = y[1] + "-" + y[2] if y and y[2] else ""
        elif r["by"] == "year of the file": to = time.strftime("%Y", time.localtime(os.path.getmtime(os.path.join(top, n))))
        else: to = os.path.splitext(n)[1].lower().strip(".")
        if to: out.append((n, to))
    return top, out, gone
def work(root, r):
    top, moves, gone = goals(root, r)
    bad = done = 0
    for n, first in gone:
        try: os.remove(os.path.join(top, n)); done += 1; print("taken out:", n, "= the same as", first)
        except OSError as e: bad += 1; print("not taken out:", n, e)
    for n, to in moves:
        base, end = os.path.splitext(n)
        goal, k = os.path.join(top, to, n), 2
        while os.path.exists(goal): goal, k = os.path.join(top, to, base + " (" + str(k) + ")" + end), k + 1
        try: os.makedirs(os.path.dirname(goal), exist_ok=True); os.rename(os.path.join(top, n), goal); done += 1; print(n, "->", to)
        except OSError as e: bad += 1; print("not moved:", n, e)
    print(done, "files done,", bad, "not"); sys.exit(1 if bad else 0)
'''


def goals(root, rule: dict) -> tuple[list, list]:
    """(what is moved where, which copies go) as SORT will do it."""
    space: dict = {}
    exec(SORT, space)                                 # noqa: S102  the app's own text above
    _top, moves, gone = space["goals"](str(root), rule)
    return moves, gone


def sort_command(rule: dict) -> str:
    return f'python -c "{SORT}work(\'.\', json.loads({json.dumps(rule, ensure_ascii=True)!r}))"'


# ---------- the one question, and the steps out of it ----------
def fill(s, r: dict) -> list[dict] | None:
    """The blanks, looked at by the app; then the steps. None = it does not fit after all."""
    name, job = r["recipe"], s.job
    form, tell = FORMS[name]
    built: dict = {}

    def ok(g) -> str:
        built.clear()
        if not g.get("fits"):                         # 12-24: every blank of the letter was filled in rightly, and "fits": false
            try:
                full = name in ("write a document", "many files", "sort files") and bool(BUILD[name](job, r, g))
            except (ValueError, KeyError, TypeError):
                full = False
            return "~you filled in all of it, and the app could do just that. fits: true, unless he wants something else than that" if full else ""
        try:
            built["steps"] = BUILD[name](job, r, g)
        except ValueError as exc:
            return str(exc)
        return ""
    got = s.ask([*p.goal_lines(r), *p.there(job, 80), *p.texts(job, p.his_words(r), 4000), "What is known:", *(p.known(r, r["goal"], 8, 1500) or ["- nothing more"]), "", f"The app has a ready way for this: {READY[name]}. It does the work itself.", "One question: what goes into its blanks?",
                 "- fits: false when he wants something else than that; then the rest does not matter.", *tell, *([ALSO] if name not in ("pc trouble", "watch") else [])], form(), ok=ok)
    if not got.get("fits") or not built.get("steps"):
        return None
    r["blanks"] = {k: v for k, v in got.items() if k not in ("fits", "also")}
    rows = [*built["steps"], *({"what": x["what"], "how": x.get("how") or "do", "seen_by": x.get("seen_by") or "", "needs": list(range(1, len(built["steps"]) + 1))} for x in got.get("also") or [] if len(x.get("what") or "") > 5)]
    r["also"] = len(rows) - len(built["steps"])
    return rows


def _some(rows, most: int = 4) -> str:
    rows = list(rows)
    return ", ".join(rows[:most]) + (f" and {len(rows) - most} more" if len(rows) > most else "")


def _sort(job, r, g) -> list[dict]:
    folder = inside(g.get("folder") or ".")
    if not folder or not (Path(job.root) / folder).is_dir():
        raise ValueError(f"folder: there is no folder {g.get('folder')}")
    head = "" if folder == "." else folder + "/"
    short = lambda n: str(n).replace("\\", "/").removeprefix("./").removeprefix(head).strip("/")   # noqa: E731
    groups = [{"to": inside(short(x.get("to") or "")), "files": [short(n) for n in x.get("files") or []]} for x in g.get("groups") or []]
    if any(not x["to"] or x["to"] == "." for x in groups):
        raise ValueError("groups: \"to\" is the name of a folder in the folder that is sorted")
    rule = {"folder": folder, "sort": bool(g.get("sort")), "by": g.get("by") or "groups", "groups": groups, "leave": [x for n in g.get("leave") or [] if (x := short(n))], "copies": bool(g.get("copies"))}
    moves, gone = goals(job.root, rule)
    if rule["sort"] and rule["by"] == "groups":
        here = [n for n in (q.name for q in (Path(job.root) / folder).iterdir() if q.is_file())]
        for x in groups:
            for n in x["files"]:
                if not any(re.fullmatch(re.escape(n.lower()).replace(r"\*", ".*").replace(r"\?", "."), h.lower()) for h in here):
                    raise ValueError(f"groups: no file there is called {n}")
    if rule["sort"] and rule["by"] != "groups":       # 12-24: "pictures into in/pictures", and the files went into in/jpg and in/png
        goal = p.his_words(r).replace("\\", "/")
        asked = [m for m in dict.fromkeys(re.findall(rf"(?:into|to|in|nach)\s+(?:the folder )?({re.escape(folder)}/[\w -]*\w)(?=[\s,.;]|$)", goal, re.I) if folder != "." else [])]
        lost = [a for a in asked if short(a).split(" ")[0].lower() not in {t.lower() for _n, t in moves}]
        if lost:
            raise ValueError(f"by: he names the folders himself ({', '.join(lost[:5])}). by = groups, and for each of them which files go there; what stays where it is goes into leave")
    if not moves and not gone:
        raise ValueError("nothing would be moved or taken out with that" + (" (there are no files with the same content)" if rule["copies"] else ""))
    to: dict = {}
    for n, t in moves:
        to.setdefault(t, []).append(n)
    said = [*([f"take out {len(gone)} copies ({_some(n for n, _f in gone)}), one of each stays"] if gone else []), *([f"move {len(moves)} files into folders: " + "; ".join(f"{t}: {_some(v, 3)}" for t, v in list(to.items())[:12])] if moves else [])]
    r["before"] = snapshot(job, folder)
    r["rule"] = rule
    return [{"what": f"in {'this folder' if folder == '.' else folder}: " + ", then ".join(said) + (f". Untouched: {', '.join(rule['leave'])}" if rule["leave"] else ""), "how": "do", "seen_by": "every file is in its folder", "ready": {"piece": "use_tool@v2", "args": {"tool": "run_command", "inputs": {"command": sort_command(rule), "cwd": str(job.root)}}}}]


def _many(job, r, g) -> list[dict]:
    way, to = g.get("way") or "text", inside(g.get("to") or ".")
    files = meant(job, g.get("files") or [], g.get("leave") or [])
    if not files:
        raise ValueError(f"files: nothing there is called {', '.join(g.get('files') or ['?'])}")
    if not to:
        raise ValueError("to: a folder inside of his folder")
    ending = re.sub(r"\W", "", g.get("ending") or "")
    args = {"files": files, "way": way, "to": "" if to == "." and not g.get("to") else to, "ending": ending, "goal": r["goal"][:1500]}
    first = []
    if way == "program":
        line = re.sub(r"[\"'](\{(?:in|out)\})[\"']", r"\1", g.get("command") or "")
        if "{in}" not in line:
            raise ValueError("command: the call with {in} for the file" + (" and {out} for the new one" if args["to"] or ending else ""))
        program = re.sub(r"^\s*(?:&\s*)?[\"']?|[\"']$", "", line.split()[0])
        args["command"], args["program"] = line, program
        if job.box and not job.box.program(program):
            first = [{"what": f"get the program {program} (install it)", "how": "do", "seen_by": f"{program} can be started"}]
        said = f"with the program {program}"
    elif way == "replace":
        pairs = [x for x in g.get("replace") or [] if x.get("old") and x["old"] != x.get("new")]
        if not pairs:
            raise ValueError("replace: the old text and the new one")
        texts = {n: peek.text(Path(job.root) / n) for n in files}
        lost = next((x["old"] for x in pairs if not any(x["old"] in t for t in texts.values())), "")
        if lost:
            raise ValueError(f"replace: {lost!r} stands in none of these files")
        args["files"], args["replace"], args["to"], args["ending"] = [n for n in files if any(x["old"] in texts[n] for x in pairs)], [{"old": x["old"], "new": x.get("new") or ""} for x in pairs], "", ""
        said = "; ".join(f"{x['old']} becomes {x.get('new') or 'nothing'}" for x in pairs)
    else:
        if len(g.get("change") or "") < 4:
            raise ValueError("change: what is done to each file?")
        dark = [n for n in files if not_text(Path(job.root) / n)]
        if dark:                                      # 12-24: voice memos were "read" as text, and the signs copied into .txt
            raise ValueError(f"way: {_some(dark)} {'is' if len(dark) == 1 else 'are'} no text that can be read, so way = text does not work for {'it' if len(dark) == 1 else 'them'}. A program must do it (way = program, one kind of file at a time; its name stands in his words or in the notes of the folder). When different kinds of files need different programs, this ready way does not fit: fits = false")
        args["change"], said = g["change"], g["change"]
    r["before"] = snapshot(job, ".")
    r["loop"] = args
    return [*first, {"what": f"{len(args['files'])} files, one after the other ({_some(args['files'])}): {said}" + (f", into the folder {args['to']}" if args["to"] else ""), "how": "do", "seen_by": "", "needs": [1] if first else [], "ready": {"piece": "each@v1", "args": args}}]


def _document(job, r, g) -> list[dict]:
    sources, out = meant(job, g.get("sources") or []), []
    if g.get("sources") and not sources:
        raise ValueError(f"sources: there is no file {g['sources'][0]}")
    for d in g.get("documents") or []:
        file = inside(d.get("file") or "")
        if not file or not re.search(r"\.\w{1,5}$", file):
            raise ValueError("documents: file = a name with its ending, in his folder")
        if file in sources:
            raise ValueError(f"{file} is one of the sources: a new text never goes over it")
        words = d.get("words") or 0
        leave = [x for x in d.get("leave_out") or [] if x.strip()]
        out.append({"what": f"write {d.get('what') or 'the text'} into {file}" + (f". It holds: {'; '.join(d.get('must') or [])}" if d.get("must") else "") + (f". Without: {', '.join(leave)}" if leave else "") + (f". Not more than {words} words" if words > 0 else ""), "how": "output", "seen_by": f"{file} is there",
                    "from": sources, "file": file, "check": {"words": max(0, words), "leave_out": leave, "sources": sources}})
    if not out:
        raise ValueError("documents: which texts?")
    r["before"] = snapshot(job, ".")
    return out


def _compare(job, r, g) -> list[dict]:
    things, points, sources = [x for x in g.get("things") or [] if x], [x for x in g.get("points") or [] if x], meant(job, g.get("sources") or [])
    web = g.get("where") == "web" or not sources
    if not web and len(things) < 2:
        raise ValueError("things: which ones are compared? They stand in his files")
    if web and p.shut(job, "web"):
        raise ValueError("where: the web is shut, only his files are there" if finders.files(job) else "fits: the web is shut and there is nothing to compare from")
    by, out = ", ".join(points), []
    if web:
        out = [{"what": f"{x}: {by}? (for this: {r['goal'][:200]})", "how": "find out", "seen_by": ""} for x in things[:5]] or [{"what": f"Which ones come into question, and how are they by {by}: {r['goal'][:300]}?", "how": "find out", "seen_by": ""}]
    needs, check = list(range(1, len(out) + 1)), {"things": things, "sources": sources, "words": 0, "leave_out": []}
    table, advice = inside(g.get("table") or "") if g.get("table") else "", inside(g.get("advice") or "") if g.get("advice") else ""
    if {table, advice} & set(sources):
        raise ValueError("table and advice are new files, not one of the sources")
    if table:
        out.append({"what": f"write a table of {', '.join(things) or 'all of them'} by {by} into {table}", "how": "output", "seen_by": f"{table} is there", "needs": needs, "from": sources, "file": table, "check": {**check, "table": table.lower().endswith((".csv", ".tsv"))}})
    out.append({"what": f"say which one is right for him and why ({by})" + (f", as a short text into {advice}" if advice else ""), "how": "output", "seen_by": f"{advice} is there" if advice else "", "needs": needs, "from": sources, "file": advice, "check": {**check, "things": [], "one_of": things}})
    r["before"] = snapshot(job, ".")
    return out


def _install(job, r, g) -> list[dict]:
    program = str(g.get("program") or "").strip()
    if not re.fullmatch(r"[\w.+\-]{2,40}", program):
        raise ValueError("program: the one word it is started with")
    there = bool(job.box and job.box.program(program))
    out = [] if there else [{"what": f"install the program {program}" + (f" with: {g['how']}" if g.get("how") else ""), "how": "do", "seen_by": f"{program} can be started"}]
    out += [{"what": x, "how": "do", "seen_by": "", "needs": [] if there else [1]} for x in g.get("settings") or [] if len(x) > 4]
    r["program"] = program
    return out or [{"what": f"tell him that {program} is on this computer already, and how it is started", "how": "output", "seen_by": ""}]


def _trouble(job, r, g) -> list[dict]:
    out = []
    for x in g.get("steps") or []:
        what = str(x.get("what") or "").strip()
        if len(what) > 4:
            mine = re.match(r"^\W*you\s*:\s*", what, re.I)
            out.append({"what": f"Please do this: {what[mine.end():]} Say \"done\", or what came of it." if mine else what, "how": "ask" if mine else "do", "seen_by": "", "risk": x.get("risk") or "no"})
    if not out:
        raise ValueError("steps: what is done about it?")
    r["asks_him"] = f"Is it right again now? {g.get('see') or ''}".strip()
    return [*out, {"what": r["asks_him"], "how": "ask", "seen_by": "", "needs": []}]


def _watch(job, r, g) -> list[dict]:
    thing = g.get("thing") or r["goal"]
    r["clock"] = [e["id"] for e in clock.rows(job.base)] if job.base else []
    return [{"what": f"put on the clock: {thing}", "how": "do", "seen_by": "it is on the clock", "ready": {"piece": "later@v1", "args": {"thing": thing, "message": r["goal"]}}}]


BUILD = {"sort files": _sort, "many files": _many, "write a document": _document, "compare": _compare, "install": _install, "pc trouble": _trouble, "watch": _watch}


# ---------- a text: what the app can see in it ----------
def flaws(job, text: str, check: dict, known: str) -> str:
    """What is wrong with a text for him, or "". ~ = a guess of the app."""
    words, low = len(text.split()), text.lower()
    if check.get("words") and words > check["words"] * 1.05:
        return f"it has {words} words, {check['words']} at most"
    bad = next((x for x in check.get("leave_out") or [] if re.search(rf"(?<!\w){re.escape(x.lower())}(?!\w)", low)), "")
    if bad:
        return f"he does not want {bad!r} in it"
    gone = [x for x in check.get("things") or [] if x.lower() not in low]
    if gone:
        return f"~{', '.join(gone[:4])} is missing in it"
    if check.get("table"):
        rows = [x for x in csv.reader(io.StringIO(text.strip()), delimiter=";" if text.count(";") > text.count(",") else ",") if x]
        if len(rows) < 2 or len({len(x) for x in rows}) != 1:
            return "a table: one line for each, the same number of cells in every line, a cell with a comma in it stands in \"quotes\", nothing before or after"
    if check.get("one_of") and not any(x.lower() in low for x in check["one_of"]):
        return f"~it must name one of them: {', '.join(check['one_of'][:8])}"
    made_up = [n for n in pages.numbers_missing(re.sub(r"(?m)^\s*\d+[.)]\s", "", text), known) if len(n) > 1]
    return f"~these figures stand nowhere above: {', '.join(made_up[:5])}. Is each of them reckoned right?" if made_up else ""


# ---------- at the end: what the app sees by itself ----------
def snapshot(job, folder: str) -> dict:
    """What lies there, by its content: so nothing can get lost without being seen."""
    out, top = {}, Path(job.root) / folder
    if not job.root or not top.is_dir():
        return {"folder": folder, "files": {}}
    names_ = [n for n in finders.everything(job) if folder == "." or n.startswith(folder.rstrip("/") + "/")]
    for n in names_[:5000]:
        out[n] = _mark(Path(job.root) / n)
    return {"folder": folder, "files": out, "many": len(names_)}


def _mark(path: Path) -> str:
    try:
        size = path.stat().st_size
        if size > 50_000_000:
            return f"{size} bytes"
        return hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    except OSError:
        return "?"


def look(job, r: dict) -> tuple[list[str], bool]:
    """(what is wrong, by what the app can see; is that all there is to see: then nobody needs to be asked whether it is complete)."""
    name, bad = r.get("recipe"), []
    before = (r.get("before") or {}).get("files") or {}
    now = snapshot(job, (r.get("before") or {}).get("folder") or ".")["files"] if before else {}
    if name == "sort files" and r.get("rule"):
        rule = r["rule"]
        kept = set(now.values())
        bad += [f"lost: {n}" for n, m in before.items() if m not in kept][:10]
        if not r.get("also"):
            head = "" if rule["folder"] == "." else rule["folder"] + "/"
            bad += [f"{n} was to stay untouched" for n, m in before.items() if any(n.removeprefix(head).startswith(k.rstrip("/") + "/") or n.removeprefix(head) == k for k in rule["leave"]) and now.get(n) != m][:5]
            moves, gone = goals(job.root, rule)
            bad += [f"not moved yet: {n}" for n, _t2 in moves[:5]] + [f"still there twice: {n}" for n, _f in gone[:5]]
        return bad, not r.get("also")
    if name == "many files" and r.get("loop"):
        mine = set(r["loop"]["files"]) if not r["loop"]["to"] and not r["loop"]["ending"] else set()
        if not r.get("also"):
            bad += [f"lost or changed: {n}" for n, m in before.items() if n not in mine and now.get(n) != m][:10]
        bad += [f"lost: {n}" for n in mine if n not in now][:10]
        return bad, not r.get("also")
    if name in ("write a document", "compare"):
        for s in r["steps"]:
            if s.get("file") and s["state"] == "done":
                text = peek.text(Path(job.root) / s["file"])
                bad += [f"{s['file']} is not there or empty"] if not text.strip() else [f"{s['file']}: {w}"] if (w := flaws(job, text, {**s["check"], "sources": []}, text)) and not w.startswith("~") else []
        bad += [f"changed: {n}" for s in r["steps"][:1] for n in s.get("from") or [] if n in before and now.get(n) != before[n]][:5]
        return bad, False
    if name == "install" and r.get("program") and job.box and not job.box.program(r["program"]):
        return [f"the command {r['program']} is not there yet"], False
    if name == "watch" and job.base:
        fresh = [e for e in clock.rows(job.base) if e["id"] not in (r.get("clock") or [])]
        return ([] if fresh else ["nothing was put on the clock"]), True
    if name == "pc trouble":
        said = next((s["result"] for s in reversed(r["steps"]) if s["how"] == "ask" and s["state"] == "done" and s["what"].startswith("Is it right again")), "")
        if re.search(r"\b(?:no|not|still|nein|nicht|immer noch|doesn'?t|isn'?t|same)\b", said, re.I):
            return [f"he says it is not right yet: {said[:200]}"], False
        return [], bool(said)
    return bad, False
