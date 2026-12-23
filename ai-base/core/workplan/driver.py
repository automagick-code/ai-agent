"""The driver (setting plan.driver): the app walks a ready-made flow and runs the fixed commands itself; the model does only the step
in front of it, with only the tools for that step, and closes it with one tool, done. See claude/DESIGN-DRIVER.md.

Mixed into Plan (manager.py). Every method here is used only when self.driver is on."""
from __future__ import annotations

import json
import re
from pathlib import Path

from agent_memory import db

from .. import options, projcmds, projects, recycle, tasktree, toolkit
from ..pieces import compose
from ..policy import NotRun
from ..deepweb import job as deepweb
from . import asks, appjob, before, board, clauses, flows, hints, jobs, kinds, moves, piecework, planner, rails, results, samples, store, trials, truth

_TEXT = {"type": "string"}
DONE = {"type": "function", "function": {"name": "done", "description":
        "Finish YOUR TASK NOW. answer: the result of this step, complete (exact names, paths, lines). items: for find and understand steps, "
        "one entry per problem or place: file, line, what. The app checks them against the files and keeps them.",
        "parameters": {"type": "object", "required": ["answer"], "properties": {
            "answer": _TEXT, "items": {"type": "array", "items": {"type": "object", "required": ["file", "what"], "properties": {
                "file": _TEXT, "line": {"type": "integer"}, "what": _TEXT}}},
            "already_right": {"type": "boolean", "description": "true only if nothing has to change, because it is already as the user wants; items then name the places you checked"},
            "choice": {"type": "string", "enum": ["clear", "user"], "description": "only in a decide step that weighs options: "
                       "clear = one option is clearly best; user = it depends on the user, the app asks them"}}}}}
STUCK = {"type": "function", "function": {"name": "stuck", "description":
         "YOUR TASK NOW cannot be done as planned. why: what is in the way, and what you would need. The app then changes the plan or asks the user. "
         "wrong_plan: true only if the PLAN as a whole does another job than the user asked for; why then says what the user really wants.",
         "parameters": {"type": "object", "required": ["why"], "properties": {"why": _TEXT, "wrong_plan": {"type": "boolean"}}}}}
PROJECT = {"type": "function", "function": {"name": "project_command", "description":
           "Run one of the project's own commands by name (tests, reset, status, install, ...). The app knows the exact command and folder; "
           "you never type it. args: words after the command, only for commands that take them (install NAME VERSION, set KEY VALUE).",
           "parameters": {"type": "object", "required": ["name"], "properties": {"name": _TEXT, "args": {"type": "array", "items": _TEXT}}}}}
LOOK = {"type": "function", "function": {"name": "look", "description":
        "Find things in the project in one call: the app searches every file for the words (any case) and shows the places with their "
        "text and line numbers, best first; names = files to show (whole if small). No words and no names = the list of files. "
        "Nothing found is an answer.",
        "parameters": {"type": "object", "properties": {
            "words": {"type": "array", "items": _TEXT, "description": "names, words or short phrases to find in the files"},
            "names": {"type": "array", "items": _TEXT, "description": "files to show, e.g. shelf/persist.py"}}}}}
TABLE = {"type": "function", "function": {"name": "table", "description":
         "Compute one figure from a CSV data file; the app counts and adds, never you. where: {column: value} to keep only matching rows; "
         "group_by: a column, for one figure per group; op: count, sum, avg, min, max or list; col: the column op works on.",
         "parameters": {"type": "object", "required": ["file"], "properties": {
             "file": _TEXT, "where": {"type": "object"}, "group_by": _TEXT, "op": {"type": "string", "enum": list(moves.OPS)}, "col": _TEXT,
             "sort": {"type": "string", "enum": ["desc", "asc"]}, "limit": {"type": "integer"}}}}}
OWN = {"done", "stuck", "project_command", "look", "table"}
KEEP_TOOLS = {"look_again"}

ABOUT = """How work goes here
1. The app runs the job: it keeps the plan, runs the tests and the project's commands itself, and moves to the next step.
2. The note at the very end says YOUR TASK NOW, the tools for it, and what to give when it is done. Do only that task.
3. Finish the task with done (the note says which fields). If it cannot be done as planned: stuck, with why. If the whole PLAN is for another
   job than the user asked for: stuck with wrong_plan true, right away; the app then makes a new plan.
4. What earlier steps found stands above (their results), and the current text of the places they found is in the note (WHAT IS KNOWN).
5. Messages starting [app note] or [check] are from the app, not from the user."""

# What the app does after the model calls done, per step kind. Probe 12-19 (rename, all edits made): without this line the model
# sometimes wrote a check script (it wanted to "test its work"), with it 10/10 called done.
AFTER = {
    "find": "AFTER DONE: the app keeps your findings (they show under WHAT IS KNOWN) and opens the next step.",
    "understand": "AFTER DONE: the app keeps your explanation and opens the next step.",
    "decide": "AFTER DONE: the app keeps your decision; the next step carries it out.",
    "change": "AFTER DONE: the app runs all the tests itself and shows you the result in the next step. In this step you cannot run "
              "anything: do not write check scripts or extra files.",
    "write": "AFTER DONE: the app checks that the file is there and moves on.",
    "check": "AFTER DONE: the app moves on, or adds a step to fix what failed.",
    "ask": "AFTER THAT: the user reads your message; their answer opens the next step.",
    "web": "AFTER DONE: the app keeps your findings with their sources and opens the next step.",
}

# The general role ("Do it all") was written for working alone; in a driven job some of its lines contradict the app (12-19 prompt
# of the rename run: "Test your work before you say it is done" with no tool to run anything). Only these lines change, in driver
# mode only; the role file itself stays as the user wrote it.
ROLE_SWAP = [
    (re.compile(r"^You are a careful local agent on a Windows PC\..*$", re.M),
     "You are a careful local agent on a Windows PC. The app runs the job step by step; you do the step in front of you."),
    (re.compile(r"^- This is Windows\. To find text use search_files.*$", re.M), "- This is Windows. Quote paths."),
    (re.compile(r' "ai agent" is the project in [^\n]*?\.(?=\n|$)'), ""),
    (re.compile(r"^- For a job with several steps, keep going until every step is done\..*\n?", re.M), ""),
    (re.compile(r"^- When you find out how something is done here.*\n?", re.M), ""),
    (re.compile(r"^- Test your work before you say it is done\.\n?", re.M), ""),
]


_REAL_CHOICE = re.compile(r"\b(?:pay|paid|price|cost|licen[cs]e|install|buy|account|sign.?up|log.?in|password|which (?:one|option)|"
                          r"prefer|budget|your (?:choice|call|decision)|nothing (?:at all )?(?:was )?found|no results?)\b", re.I)
_DELEGATED = re.compile(r"\b(?:find|pick|choose|get|use|install) (?:me )?(?:the|whatever is|whichever is) best\b|\byou (?:choose|pick|decide)\b|"
                        r"\bwhichever (?:you think|is best)\b|\bup to you\b|\byour (?:pick|call)\b", re.I)   # 12-20 bench 038 research_install r2
_WANTS_OUTPUT = re.compile(r"\b(?:run it|then run|output of|result of running|the --?\w+ (?:of|for)|(?:put|write|include|add) "
                          r"(?:the|its) (?:result|output|summary)|actual (?:run )?output)\b|--summary\b", re.I)
_INSTALLS = re.compile(r"\binstall", re.I)   # a job that installs: the user picks first unless plan.pick = install
ASK_PICK = ("Ask the user which one to go with. Nothing is installed or changed before they answer. In the question: RECOMMEND one "
            "and say why; list the others you considered and why you did not pick them; mark each fact as verified (a page the app "
            "opened says it) or unverified, and as official (the maker's own site or docs) or community (forums, blogs). End with "
            "the question.")
_NOT_STUCK = re.compile(r"\bnot (?:really )?stuck\b|\benough to (?:proceed|go on|continue|start|build)\b|\bI have enough\b|"
                        r"\bcan (?:proceed|go on|continue)\b|\bready to (?:proceed|implement|build)\b|"
                        r"\bnot (?:yet )?(?:reached|at) a point where I (?:can(?:no|')?t|cannot)\b|"     # 12-20 bench 038 web_decompile
                        r"\bwant(?:ed)? to (?:gather|get|nail down|check|verify|confirm|look up|find) (?:a few|a couple|more|some|one more)\b", re.I)
_WRONG_PLAN = re.compile(r"\bwrong (?:plan|job)\b|\b(?:plan|job type|steps?)\b[^.\n]{0,30}\b(?:do(?:es)?(?: not|n'?t) (?:match|fit)|(?:is|are) for (?:another|a different|some other))\b", re.I)
_SCRATCH = re.compile(r"(^_)|check|verify|scratch|tmp|temp|debug|cleanup|probe|try_?it", re.I)
_SCRIPT = {".ps1", ".bat", ".cmd", ".sh", ".vbs"}


def off_path(kind: str, path: str, root: str, asked: str = "") -> str:
    """Why a write is off the job's path ("" = fine). The first off-path move must be caught: 12-19 rename, one check script in
    the change step turned into 15 cleanup scripts. Scratch files and scripts are refused; real new modules are not."""
    from pathlib import Path
    if kind not in ("change", "write") or not path:
        return ""
    p = Path(path) if Path(path).is_absolute() or not root else Path(root) / path
    if p.exists():
        return ""
    if root and not str(p).lower().startswith(str(Path(root)).lower()):
        return f"{p} is outside the project ({root}). This job only changes files in the project."
    if asked and re.search(r"(?<![\w.-])" + re.escape(p.name) + r"(?![\w-])", asked, re.I):
        return ""                                 # 12-20 task linecheck: the user asked for check_lines.py by name; it is no scratch file
    if p.suffix.lower() in _SCRIPT:
        return f"{p.name} is a script, and nothing can be run in this step. The app runs the tests itself after done."
    if _SCRATCH.search(p.stem) and "tests" not in [x.lower() for x in p.parts[:-1]]:
        return f"{p.name} looks like a scratch file (a check or a try-out). Do not make extra files: the app checks the work itself after done."
    return ""


def _check_made(plan, step: dict) -> tuple[bool, str]:
    """The files this job wrote: are they there, and does Python compile (nothing is run)."""
    paths = list(dict.fromkeys(str(c["what"]).strip() for c in store.job_calls(plan.lt.goal_id)
                               if c["ok"] and c["tool"] in ("write_file", "edit_file")))
    if not paths and plan._dstate().get("already"):
        return True, "Nothing was written: it was right already."
    if not paths:
        return False, "No file was written in this job."
    lines, ok = [], True
    for path in paths:
        full = plan._full_path(path)
        if not full:
            ok = False
            lines.append(f"{path}: NOT THERE")
            continue
        if full.lower().endswith(".py"):
            try:
                compile(Path(full).read_text(encoding="utf-8", errors="replace"), full, "exec")
            except SyntaxError as exc:
                ok = False
                lines.append(f"{full}: does not compile: line {exc.lineno}: {exc.msg}")
                continue
            lines.append(f"{full}: there, compiles")
        else:
            size = Path(full).stat().st_size
            ok = ok and size > 0
            lines.append(f"{full}: there, {size} bytes" + ("" if size else " (EMPTY)"))
    wrong = plan._started() if ok else ""
    return ok and not wrong, "\n".join(lines + ([wrong] if wrong else []))


_ABSENT = re.compile(r"\b(?:not there|not (?:in|on) (?:the )?(?:project|disk)|no such|does(?:n'?t| not) exist|missing|"
                     r"not found|none (?:exists?|on disk)|no \S+ (?:file )?(?:exists|on disk)|no longer|any ?more|(?:was |been |is )?(?:gone|removed|deleted))\b", re.I)
WEB_BUDGET, WEB_MAX = 10, 18         # web steps: searches are slow (spaced out), pages are long
_URL = re.compile(r"https?://[^\s)\]>\"'`,]+")
_QUOTED = re.compile(r"`([^`\n]{8,200})`")   # code the model quotes in an item: checked against the file (not "..." prose)
_CITED = re.compile(r"[\w./\\-]+\.(?:md|txt|py|json|csv|rst|html?|ya?ml|toml|ini|cfg)\b", re.I)


def _check_sources(plan, step: dict) -> tuple[bool, str]:
    """research: the files written are there (as "made"), and every file the doc names as a source exists in the project."""
    ok, out = _check_made(plan, step)
    root = Path(plan._proot() or ".")
    made = [str(c["what"]).strip() for c in store.job_calls(plan.lt.goal_id) if c["ok"] and c["tool"] in ("write_file", "edit_file")]
    names = {Path(m.replace("\\", "/")).name.lower() for m in made}
    have = {p.name.lower() for p in root.rglob("*") if p.is_file()} if root.is_dir() else set()
    cited, missing = set(), set()
    for m in made:
        full = plan._full_path(m)
        if not full:
            continue
        for hit in _CITED.findall(Path(full).read_text(encoding="utf-8", errors="replace")):
            name = Path(hit.replace("\\", "/")).name.lower()
            if name in names:
                continue
            cited.add(name)
            if name not in have:
                missing.add(hit)
    if not cited:
        return False, out + "\nNo source file is named in the doc: name the file each point comes from."
    if missing:
        return False, out + "\nNamed as sources but NOT in the project: " + ", ".join(sorted(missing)) + ". Use only files that exist."
    return ok, out + f"\nSources named: {len(cited)}, all in the project."


def _app_answers(plan) -> tuple[str, str]:
    """App job: (what the decide step said should change, the user's reply at the ask step or "")."""
    steps = plan.steps()
    decide = next((str(x["answer"] or "") for x in reversed(steps) if x["kind"] == "decide" and x["done"]), "")
    asked = next((str(x["answer"] or "") for x in reversed(steps) if x["kind"] == "ask" and x["done"]), "")
    return decide, asked.split("The user answered:", 1)[1].strip() if "The user answered:" in asked else ""


def _check_apply(plan, step: dict) -> tuple[bool, str]:
    """App job: makes the change the user said yes to, then reads it back (12-20)."""
    decide, reply = _app_answers(plan)
    want = appjob.wanted(decide)
    lines, bad = appjob.plan_of(want, appjob.read_settings(plan.base))
    if not reply or not appjob.said_yes(reply):
        return True, ("NOTHING WAS CHANGED: the user did not say yes" + (f" (they said: {reply[:200]})" if reply else "")
                      + ". Tell the user plainly that nothing was changed.")   # 12-20 bench 038: "WORKED" read as "changed"
    out, changes = [], {}
    for key, raw in want["set"]:
        try:
            changes[key] = appjob.value_for(key, raw)
        except ValueError:
            pass
    if changes:
        appjob.write_settings(plan.base, changes)
        now = options.Options(appjob.read_settings(plan.base))
        for key, value in changes.items():
            out.append(f"{key} is now {appjob._shown(now(key))}" + ("" if now(key) == value else " (NOT what was asked)"))
    for words in want["remember"]:
        out.append(str(plan._memory({"op": "remember", "text": words}, plan._run))[:300])
    for n in want["forget"]:
        out.append(str(plan._run("memory", {"op": "drop", "id": n}) if plan._run else f"#{n}: memory tool not ready")[:300])
    if bad:
        out += [f"Not changed: {b}" for b in bad]
    if not out:
        return False, "Nothing to change: the decide step named no setting or memory the app knows."
    return not any("NOT" in o for o in out), "Done by the app:\n" + "\n".join(out)


APP_CHECKS = {"made": _check_made, "sources": _check_sources, "apply": _check_apply, "putback": lambda plan, step: plan._put_back()}


def driver_system(text: str) -> str:
    for pattern, new in ROLE_SWAP:
        text = pattern.sub(new, text)
    return text.rstrip() if text.endswith("\n") else text


TASK = {
    "find": "Use look with the words and names you are after (one call can take several); it shows the places with line numbers. "
            "As soon as you have the places, call done (the app checks them; no need to read them again to be sure).",
    "understand": "If WHAT IS KNOWN already lets you say how it works or why it goes wrong, call done now (no more looking). "
                  "Else use look (or read_file) for the missing part only, then call done.",
    "decide": "No looking needed unless something is missing: decide from what is known, then call done.",
    "change": "Make the changes with edit_file (use the exact current text shown in WHAT IS KNOWN or read the file first). When all changes "
              "for this step are made, call done. The app runs the tests after you.",
    "write": "Write the file(s) with write_file or edit_file, then call done.",
    "web": "Search several times with different words; open the 2-4 best pages with web_fetch (official sites and docs, maintainers, "
           "recent comparisons). Facts come only from pages and results you saw, each with its address. Then call done.",
    "check": "Run it, then call done with what it showed.",
    "ask": "Write to the user what this step says, in plain words (no tool), then stop.",
}


class Driver(truth.Truth, piecework.PieceWork):
    # ---------- state of the flow ----------
    def _dstate(self) -> dict:
        try:
            return json.loads(db.get_setting(f"driver:{self.lt.goal_id}") or "{}") or {}
        except (ValueError, TypeError):
            return {}

    def _dsave(self, st: dict) -> None:
        db.set_setting(f"driver:{self.lt.goal_id}", json.dumps(st))

    def _flow_plan(self, message: str, flow: str = "") -> bool:
        """A known job type: its steps go in, and the model is not asked to plan. False = not a known type. flow: the job, already picked."""
        if not flow and (compose.maker(message) or compose.named(message, getattr(self, "base", None))):       # the user names one of their own pieces
            return self._compose_plan(message)
        if not flow:
            routed = self._model_route(message)
            if routed is not None:
                return routed
        forced, flow = flow, flow or jobs.classify(message)
        if not flow and self.ask and (planner.needed(message) or jobs.about_files(message)) and self._compose_plan(message):
            return True                               # 12-21: no job fits as a whole: puzzle pieces
        if not flow and self.ask and (planner.needed(message) or jobs.about_files(message)):   # no keyword fits: the model picks
            flow = jobs.pick(self.ask, message)
            if flow:
                self.extra += f"The app sorted this request as a {flow} job (the model picked it from the job list).\n"
        if not flow:
            return False
        st = {"flow": flow, "app": {}, "rules": {}, "rounds": 0, "found": [], **({"follows": self._follows} if self._follows else {})}
        root = self._proot()
        made = {jobs.target(a).replace("\\", "/").lower() for _, a in (jobs.recipe(message) or [(flow, message)])} - {""}
        if flow in jobs.MAKERS:                       # 12-20 reserve: a feature's doc (docs/RESERVE.md) is made too, not missing
            made |= {g.replace("\\", "/").lower() for g in flows.missing_named(message, root)}
        gone = [g for g in flows.missing_named(message, root) if g.replace("\\", "/").lower() not in made]   # the file the job makes is not missing
        if made:
            st["made"] = sorted(made)                     # files the job makes: naming one in done before it exists is fine
        if gone:
            st["missing"] = gone
        kinds_named = {k.lower() for k in re.findall(r"\b(json|csv|xml|ya?ml|ini|toml|sqlite|db)\s+files?\b", message, re.I)}
        for ext in sorted(kinds_named):              # 12-19..12-20 rename: "the JSON file" = the format, hunted on disk 10+ times
            if root and Path(root).is_dir() and not any(Path(root).rglob(f"*.{ext}")):
                st.setdefault("facts", []).append(
                    f"There is no .{ext} file in the project (checked by the app). \"{ext.upper()} file\" in the request means the "
                    f"format the code writes and reads (look for the code that saves and loads it), not a file on disk.")
        if flow == "change" and clauses.deletes(message):     # "move a.py to b/c.py": the new place is not missing
            gone = [g for g in gone if g in clauses.deletes(message)]
            st.pop("missing", None)
            if gone:
                st["missing"] = gone
        lost = flow == "change" and gone and len(gone) == len(flows.named(message)) and not re.search(r"\b(?:to|into|as|called|named)\s+[`\"']?" + re.escape(gone[0]), message)
        if gone and (lost or flow in ("fix", "answer", "investigate", "transform")):   # what the job is about is not there: say so
            near = sorted({p.name for name in gone for p in [Path(root) / name.replace("\\", "/")] if p.parent.is_dir()
                           for p in p.parent.iterdir() if p.is_file()})[:20]
            store.add(self.lt.goal_id, "ask", f"Tell the user that {', '.join(gone)} is not in {root} (checked by the app)"
                      + (f"; files there: {', '.join(near)}" if near else "") + ". Ask how to go on. Do not look further.")
            self._dsave(st)
            tasktree.advance(self.lt.goal_id)
            return True
        parts = [(forced, message)] if forced else jobs.recipe(message) or [(flow, message)]
        nothing = bool(root) and Path(root).is_dir() and not any(not f.startswith(".") for f in self._files())
        web = any(k == "web" for j, a in parts for k, *_ in jobs.steps(j, a))
        if nothing and not web and parts[0][0] in ("fix", "change", "answer", "investigate", "transform", "analyze", "putback"):   # 12-21: a login page fixed in an empty folder
            store.add(self.lt.goal_id, "ask", f"Tell the user that {root} is empty (checked by the app: no files at all), so there is nothing to work on there. "
                      "Ask which folder they mean, or what should be made there")
            self._dsave(st)
            tasktree.advance(self.lt.goal_id)
            return True
        if nothing:
            st.setdefault("facts", []).append(f"{root} is empty: there are no files to look at. Everything this job needs is made new.")
        if len(parts) > 1:                            # several jobs in a row: each keeps its own flowchart; the note says which one is on
            st["flow"], st["parts"], st["of"] = parts[0][0], [{"job": j, "ask": a} for j, a in parts], {}
        for i, (job, ask) in enumerate(parts):
            skip = bool(i) and parts[i - 1][0] == "investigate" and job in ("fix", "change")   # the cause is known: no second search
            for kind, title, app, rules in jobs.steps(job, ask):
                if skip and kind == "find":
                    skip = False
                    continue
                if nothing and kind == "find" and job in ("create", "feature"):
                    continue
                task_id = store.add(self.lt.goal_id, kind, title)
                if app:
                    st["app"][str(task_id)] = app
                if rules:
                    st["rules"][str(task_id)] = rules
                if len(parts) > 1:
                    st["of"][str(task_id)] = i
        st["web"] = any(s["kind"] == "web" for s in store.steps(self.lt.goal_id))
        try:                                          # 12-20 memory: results of earlier jobs that match, found by the app
            cards = results.match(message, self._project_id(), self._scope())
            if cards:
                st["earlier"] = results.shown(cards)
        except Exception:
            pass
        self._dsave(st)
        tasktree.advance(self.lt.goal_id)
        return True

    def _replan(self, now: dict, why: str) -> str:
        """12-21 (task logtimes: a build request sorted as "draft a message"; the model saw it and followed the plan anyway). The model
        says the whole plan is for another job: the app sorts the request again without that job, once, and only before any file changed."""
        st = self._dstate()
        if st.get("replanned") or self._edited() or not self.ask or not self.mine:
            return ""
        job = store.message(self.lt.goal_id) or self.message
        new = jobs.pick(self.ask, f"{job}\n\n(What is really wanted, said by the one doing it: {why})", without=[self._job_of(now) or st.get("flow", "")])
        self.close(now, f"The plan did not fit the request: {why}", "", "dropped", by_app=True)
        for s in self.steps():
            if not s["done"]:
                store.close(s, store.DROPPED + "the plan was for another job", "", "dropped")
        made = self._flow_plan(job, new) if new else False
        if not made:
            self._own_plan(job, planner.make(self.ask, job, self.allowed(), self._project(), []))
        st = self._dstate()
        st["replanned"] = 1
        self._dsave(st)
        tasktree.advance(self.lt.goal_id)
        nxt = self.now()
        return "Thank you. The app made a new plan" + (f" ({new} job)" if new else "") + f"; it is in the note. NOW: {board.step_line(nxt)}" if nxt else "Noted."

    def _own_plan(self, message: str, rows: list) -> None:
        """No job fits: the model's own steps, made safe by the app the way the jobs are. A check after changes is a real test run when
        the project has tests (with the same limited fix rounds), and every file asked for has a step."""
        rows = [(k, t, "", {}) for k, t in rows]
        if rows and jobs.planner.hands_off(message):
            rows = [r for r in rows if r[0] not in ("change", "write")] or rows
        if "tests" in self._commands() and any(k == "change" for k, *_ in rows):
            last = max(i for i, r in enumerate(rows) if r[0] == "change")
            later = [i for i, r in enumerate(rows) if r[0] == "check" and i > last]
            test = ("check", "Run the tests", "tests", {"fail": "repair"})
            hit = next((i for i in later if re.search(r"\btests?\b", rows[i][1], re.I)), None)
            if hit is not None:
                rows[hit] = test
            else:
                rows.insert(last + 1, test)
        rows = asks.cover("plan", message, rows)
        st = {"flow": "plan", "app": {}, "rules": {}, "rounds": 0, "found": [], **({"follows": self._follows} if self._follows else {}), "made": [f.lower() for f in asks.files(message)]}
        for kind, title, app, rules in rows:
            task_id = store.add(self.lt.goal_id, kind, title)
            if app:
                st["app"][str(task_id)] = app
            if rules:
                st["rules"][str(task_id)] = rules
        st["web"] = any(k == "web" for k, *_ in rows)
        self._dsave(st)

    def _proot(self) -> str:
        """The job's folder: the project's, or the folder the message names when it lies inside the project (12-20 task hwmon:
        "In ...\\playground\\real\\hwmon" ran the playground's 15 tests, not hwmon's, and called the job green)."""
        folder = projects.folder(self.lt)
        named = ""
        said = f"{self.message or ''} {(self._follows or {}).get('message', '')}"    # a follow-up works where the job before it did
        if getattr(self, "mine", False) and self.lt.goal_id is not None:
            said += " " + str(store.message(self.lt.goal_id) or "")          # 12-21 make_tool: after the reply "yes" the folder of the job was lost
        for hit in re.findall(r"(?:[A-Za-z]:\\|/)[^\s\"',]+", said):
            hit = hit.rstrip(".,:;!?)")
            if Path(hit).is_dir():
                named = hit
                break
        if folder and named:
            try:
                inside = Path(named).resolve() != Path(folder).resolve() and Path(named).resolve().is_relative_to(Path(folder).resolve())
            except (OSError, ValueError):
                inside = False
            return named if inside else folder
        return self._own_folder(folder) if folder and not named else folder or named or self._only_folder()

    def _own_folder(self, folder: str) -> str:
        """No folder named, but all this job writes lies in one part of the project that has its own tests: that part is the job's folder
        (12-21 task habits2: the project's 18 old tests ran and passed, the new program's own 17 were never run)."""
        if not getattr(self, "mine", False) or self.lt.goal_id is None:
            return folder
        try:
            top, homes = Path(folder).resolve(), set()
            for name in {str(c["what"]).strip() for c in store.job_calls(self.lt.goal_id) if c["ok"] and c["tool"] in ("write_file", "edit_file")}:
                path = (Path(name) if Path(name).is_absolute() else top / name).resolve()
                homes.add(next((d for d in path.parents if d != top and top in d.parents and d.name != "tests" and (d / "tests").is_dir()), top))
            return str(homes.pop()) if len(homes) == 1 else folder
        except (OSError, ValueError):
            return folder

    def _only_folder(self) -> str:
        """No project and no path in the message ("in the playground, ..."): the project it calls by name, else the one folder the app may use
        (12-21: look answered "the project folder is not known", and the model had no way to find out)."""
        said = f"{self.message or ''} {(self._follows or {}).get('message', '')}".lower()
        known = [p for p in projects.listing() if p["root_path"] and Path(p["root_path"]).is_dir()]
        by_name = [p for p in known if len(p["name"]) > 3 and re.search(rf"(?<![\w-]){re.escape(p['name'].lower())}(?![\w-])", said)]
        if len(by_name) == 1:
            return by_name[0]["root_path"]
        folders = [str(f) for f in self._settings().get("folders") or [] if str(f).strip() and Path(str(f)).is_dir()]
        return folders[0] if len(folders) == 1 else ""

    def _settings(self) -> dict:
        try:
            return json.loads((Path(self.base) / "config" / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _commands(self) -> dict:
        root = self._proot()
        return projcmds.listing(root, self._settings()) if root else {}

    # ---------- the tools the model sees ----------
    def _dspecs(self, specs: list) -> list:
        out = []
        for spec in specs:
            f = spec["function"]
            if f["name"] in ("step_done", "change_plan", "report", "make_tasks", "split_task", "finish_task"):
                continue
            out.append(spec)
        self._all = out + [DONE, STUCK, PROJECT, LOOK, TABLE]
        return list(self._all)

    def _offer(self) -> list:
        """Only the tools for the step in front of it (guard rails by leaving tools out, not by refusing them)."""
        now = self.now()
        if not now:                                   # 12-20 task 047: done offered after the last step -> 6 dones, "repeating done"
            return []
        if now["kind"] == "ask":                      # 12-20: no tool at all; the note said "no tool" but done was offered
            return []
        if now["kind"] in ("find", "understand", "decide") and self._looks(now) >= flows.LOOK_MAX:   # 12-20 task: decide ran 41 calls
            return [s for s in self._all if s["function"]["name"] in ("done", "stuck")]
        wanted = set(flows.TOOLS.get(now["kind"], ())) | KEEP_TOOLS | {"done", "stuck"}
        job = self._job_of(now)
        if now["kind"] == "check" or (now["kind"] == "change" and job == "operate"):
            wanted |= {"project_command"}
        if now["kind"] == "change" and job == "operate":    # 12-20 op_unknown: it typed fancylib into env.json by hand
            wanted -= {"edit_file", "write_file", "undo"}
        if now["kind"] == "change" and self._asks_delete():
            wanted |= {"delete"}                      # 12-21: "delete old.py" had no tool for it
        if self._sample_of(now):
            wanted |= {"run_command", "web_search", "web_fetch"}
        if now["kind"] in ("find", "understand") and job == "analyze":
            wanted |= {"table"}
        if now["kind"] == "write" and _WANTS_OUTPUT.search(self.message or "") and self._own_scripts():
            wanted |= {"run_command"}                 # 12-21 task logtimes2: README wanted --summary; it read 490 KB by hand for 1 h+
        if self._dstate().get("web") and now["kind"] in ("understand", "decide"):
            wanted |= {"web_search", "web_fetch"}       # checking a claim may need one more page
        if now["kind"] == "web" and self._looks(now) >= WEB_MAX:
            return [s for s in self._all if s["function"]["name"] in ("done", "stuck")]
        hand = (self._dstate().get("hand") or {}).get(str(now["id"]))
        if hand:                                      # a piece's tool that needs the user's yes: the model calls it, so the question comes up
            wanted |= {hand}
        return [s for s in self._all if s["function"]["name"] in wanted]

    def _own_scripts(self) -> list[str]:
        """The .py files this job wrote outside tests/ (the only scripts a write step may run)."""
        out = []
        for c in store.job_calls(self.lt.goal_id):
            path = str(c["what"]).strip()
            if c["ok"] and c["tool"] in ("write_file", "edit_file") and path.lower().endswith(".py") \
                    and "tests" not in [x.lower() for x in Path(path).parts[:-1]]:
                out.append(path)
        return list(dict.fromkeys(out))

    def run_allowed(self, command: str) -> str:
        """"" when a write step may run this command: python + one of this job's own scripts, nothing chained (12-21)."""
        if re.search(r"[;&|><`$]", command or ""):
            return "Only one plain command: no ; & | > < or $ here."
        if re.match(r"^\s*(?:dir|ls|gci|Get-ChildItem|Test-Path|type|cat|Get-Content|gc)\b", command or "", re.I):
            return ""                                 # 12-21 task tally: only looking (is CHANGELOG.md there?), refused 4x
        words = re.findall(r'"[^"]+"|\S+', command or "")
        own = re.split(r"[\\/]", (self._own_scripts() or ["script.py"])[0])[-1]
        if len(words) < 2 or not re.match(r'^(?:python(?:3)?(?:\.exe)?|py)$', re.split(r"[\\/]", words[0].strip('"'))[-1], re.I):
            return f"In this step run_command only looks (dir, Test-Path) or runs python with a script this job wrote: python {own} ..."
        script = words[1].strip('"').replace("\\", "/").lower()
        mine = [p.replace("\\", "/").lower() for p in self._own_scripts()]
        if not any(m.endswith("/" + script.lstrip("./")) or m == script for m in mine):
            return f"{words[1]} is not a script this job wrote. Here only these run: " + ", ".join(re.split(r"[\\/]", p)[-1] for p in self._own_scripts())
        return ""

    def _looks(self, now: dict) -> int:
        return sum(1 for c in store.calls(now["id"]) if c["tool"] not in ("done", "stuck"))

    # ---------- the app does its steps ----------
    def _drive(self) -> None:
        """While the step in front is one the app runs itself, run it, judge it, go on."""
        if not self.mine:
            return
        for _ in range(40):                           # app steps in a row (loops add some of their own)
            now, st = self.now(), self._dstate()
            if self._no_yes(now, st):
                continue
            done_tests = self._tests_written(now) if now else []
            if done_tests:                            # 12-20 reserve: tests came with the code; "write tests" next confused it
                self.close(now, "The app closed this step: the tests were already written in an earlier step ("
                           + ", ".join(done_tests) + "). The tests run in the check step.", "", "high", by_app=True)
                continue
            name = st.get("app", {}).get(str(now["id"])) if now else None
            if not name:
                return
            before = [x for x in self.steps() if x["done"] and x["n"] < now["n"]]
            if before and before[-1]["kind"] == "ask" and "The user answered:" not in str(before[-1]["answer"] or ""):
                return                                # 12-20 App job: the app's step after a question waits for the user's reply
            if name in ("loop", "each"):
                self._run_block(now)
                continue
            if name in ("try_tool", "save_piece", "draft_workflow", "propose_knowhow", "try_knowhow", "draft_project", "save_project", "deep_research", "find_out"):
                ok, out = self._pc(name, {"cwd": self._proot(), "check": lambda plan, step, name=name: plan._maker_step(step, name), "shown": f"the app: {name}"}, now)
                self.close(now, ("" if ok else "FAILED: ") + board._short(out, 3000), "", "high" if ok else "unverified", by_app=True)
                continue
            if name == "piece":                       # a puzzle piece that runs a tool
                self._piece_change(now)
                if not self._run_piece(now):
                    return
                continue
            if name in APP_CHECKS:                    # checked by the app itself, no command
                ok, out = self._pc(name, {"cwd": self._proot(), "check": APP_CHECKS[name]}, now)
                self._judge(now, name, ok, out)
                continue
            optional = name.endswith("?")
            name = name.rstrip("?")
            entry = self._commands().get(name)
            if not entry and optional:                # nice to have, not there: the step goes
                st["app"].pop(str(now["id"]), None)
                self._dsave(st)
                store.close(now, store.DROPPED + f"the project has no {name} command", "", "dropped")
                tasktree.advance(self.lt.goal_id)
                continue
            if not entry and name == "tests" and not self._maybe_tests():
                self._no_tests(now, st)               # 12-21: the model was told to "run the tests" of a project that has none
                continue
            if not entry:                             # the app has no such command here: the model does the step
                st["app"].pop(str(now["id"]), None)
                st.setdefault("hints", {})[str(now["id"])] = (f"The app knows no '{name}' command for this project, so this step is yours. Find how it is done "
                                                              "(README, files), do it, then call done.")
                self._dsave(st)
                return
            ok, out = self._pc(name, entry, now)
            self._judge(now, name, ok, out)

    def _maybe_tests(self) -> bool:
        """No test command is known, but something here says there are tests: a test folder or file, or a README that tells how to run them."""
        files = self._files()
        if any(asks.tests_written([f]) for f in files):
            return True
        for f in files:
            if "/" not in f and re.match(r"(?:readme|agents|contributing)\b", f, re.I):
                if re.search(r"\btests?\b", (Path(self._proot()) / f).read_text(encoding="utf-8", errors="replace")[:20000], re.I):
                    return True
        return False

    def _no_tests(self, step: dict, st: dict) -> None:
        """The project has no tests: a test run at the start is no step, and the search is for what the user describes, not for failing tests."""
        first = "pass_clean" in st.get("rules", {}).get(str(step["id"]), {})
        store.close(step, store.DROPPED + "the project has no tests", "", "dropped")
        if first:
            job = store.message(self.lt.goal_id) if self.mine else self.message
            find = next((s for s in self.steps() if not s["done"] and s["kind"] == "find"), None)
            if find:
                store.retitle(find["id"], "Find the cause of the problem the user describes: file, line, what is wrong and why")
                if flows.wants_test(job):
                    store.add(self.lt.goal_id, "write", f"{truth.SHOWS}: it must fail on the code as it is now", after=find)
        else:
            st["untested"] = 1
            self._dsave(st)
        tasktree.advance(self.lt.goal_id)

    def _pc(self, name: str, entry: dict, step: dict) -> tuple[bool, str]:
        """Runs a project command and puts it in the history like any tool call, so numbers, transcript and prompt stay right."""
        if entry.get("check"):
            ok, out = entry["check"](self, step)
            shown = entry.get("shown") or f"the app checks the files ({name})"
        else:
            more = projcmds.extra_args(name, self.message)
            before = self._files() if name == "tests" else set()
            ok, out = projcmds.run(entry, more)
            shown = projcmds.shown(entry, more)
            left, gone = self._sweep(before) if name == "tests" else ([], [])
            wrong = self._started() if name == "tests" and ok else ""
            wrong = wrong or (self._old_tests() if name == "tests" and ok else "")
            if wrong:                                 # 12-21: a new script that cannot even start is no pass
                ok = False
                out += "\n" + wrong
            if left:                                  # 12-20 bug_hunt: a new test saved shelf.json into the project and left it
                ok = False
                out += ("\nLEFT BEHIND by the test run: " + ", ".join(left) + (" (the app removed " + ", ".join(gone) + ")" if gone else "")
                        + ". Tests must not leave files in the project: write them in a temp folder (tempfile.TemporaryDirectory). "
                          "Counted as a failed check.")
        ok, out = self._doubt(name, ok, str(out))
        hint = "" if ok else hints.known(out, self._proot())
        if hint:
            out = str(out) + f"\nWHAT IS WRONG (seen by the app): {hint}"
        call_id = f"app_{len(self.history)}"
        self.history.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": call_id, "type": "function", "function": {"name": "project_command", "arguments": json.dumps({"name": name})}}]})
        number = self.count() + 1
        self.history.append({"role": "tool", "tool_call_id": call_id, "content":
                             f"[project_command, call {number}: {'WORKED' if ok else 'FAILED'}, run by the app]\nran: {shown}\nin: {entry['cwd']}\n{out}"})
        store.call(self.lt.goal_id, step["id"], self.chat, number, "project_command", f"{name}: {shown}", f"pc:{name}:{number}",
                   f"the app runs {name}", ok, name == "reset", out[:600])
        store.keep(self.chat, number, "run", rails.run_note(f"{name} ({shown})", ok, out))
        return ok, out

    def _judge(self, step: dict, name: str, ok: bool, out: str) -> None:
        """A step the app ran: its outcome, then what the job's flowchart says for that outcome (jobs.py rules)."""
        st = self._dstate()
        note = rails.run_note(name, ok, out)
        left = next((l for l in str(out).splitlines() if l.startswith("LEFT BEHIND")), "")
        if left:                                      # the tests themselves passed: say what failed the check
            note += "\n" + left
        if "WHAT IS WRONG (seen by the app)" in str(out):
            note += "\n" + str(out)[str(out).index("WHAT IS WRONG (seen by the app)"):][:700]
        for extra in (truth.START, truth.OLD):        # with the app's hint how to repair it
            if extra in str(out):
                note += "\n" + str(out)[str(out).index(extra):][:1200]
        if name not in ("tests", "made", "sources"):
            self.close(step, note, "", "high" if ok else "unverified", by_app=True)
            return
        result = jobs.outcome(ok, self._changed_any() or name in ("made", "sources"))
        action = jobs.rule(st.get("rules", {}).get(str(step["id"]), {}), result)
        getattr(self, f"_act_{action}", self._act_next)(step, name, note, st)

    # ---------- what a flowchart can do on an outcome ----------
    def _act_next(self, step: dict, name: str, note: str, st: dict) -> None:
        self.close(step, note, "", "high", by_app=True)

    def _act_failing(self, step: dict, name: str, note: str, st: dict) -> None:
        """Tests fail before anything changed: which ones is kept, so a new failure can be told from an old one. A test the user wants
        for the problem gets its step here too (12-21: only a run without failures added it)."""
        st["failing"] = list(trials.failing(note))
        self._dsave(st)
        self.close(step, note, "", "high", by_app=True)
        find = next((s for s in self.steps() if not s["done"] and s["kind"] == "find"), None)
        if find and flows.wants_test(store.message(self.lt.goal_id) if self.mine else self.message):
            store.add(self.lt.goal_id, "write", f"{truth.SHOWS}: it must fail on the code as it is now", after=find)
        tasktree.advance(self.lt.goal_id)

    def _act_bug_report(self, step: dict, name: str, note: str, st: dict) -> None:
        """All tests pass before anything changed. The user said tests fail: nothing to fix. Else it is a bug report that no test
        catches yet: find the cause in the code, show it with a test if asked, fix it (bench 12-19 bug_hunt)."""
        job = store.message(self.lt.goal_id) if self.mine else self.message
        if flows.reports_failing_tests(job):
            self._act_nothing_to_fix(step, name, note, st)
            return
        self.close(step, note + "\nAll tests pass, so no test shows the problem yet: find its cause in the code, then fix it.", "", "high", by_app=True)
        find = next((s for s in self.steps() if not s["done"] and s["kind"] == "find"), None)
        if find:                                      # the flow's title speaks of failing tests: none fail here
            store.retitle(find["id"], "Find the cause of the problem the user describes (no test catches it yet): file, line, what is wrong and why")
        if find and flows.wants_test(job):
            store.add(self.lt.goal_id, "write", f"{truth.SHOWS}: it must fail on the code as it is now", after=find)
        tasktree.advance(self.lt.goal_id)

    def _act_nothing_to_fix(self, step: dict, name: str, note: str, st: dict) -> None:
        self.close(step, note + "\nAll tests pass already: nothing to fix.", "", "high", by_app=True)
        for s in self.steps():
            if (not s["done"] and not st.get("app", {}).get(str(s["id"])) == "reset"
                    and not (s["kind"] == "write" and s["title"].endswith("as the user asked"))):   # 12-21: a file the user wants stays
                store.close(s, store.DROPPED + "all tests pass already", "", "dropped")
        tasktree.advance(self.lt.goal_id)

    def _act_repair(self, step: dict, name: str, note: str, st: dict) -> None:
        """Failing after a change: one more fix step and the same check again, at most LIMITS rounds, then ask the user. From the
        second round a small investigation comes first (why did the last fix not work?): blind retries were the 12-18 loops."""
        part = st.get("of", {}).get(str(step["id"]))
        job = st["parts"][part]["job"] if st.get("parts") and part is not None else st.get("flow")
        limit = jobs.LIMITS.get(job, flows.FIX_ROUNDS)
        st["rounds"] = int(st.get("rounds", 0)) + 1
        self.close(step, note, "", "high", by_app=True)
        what = "the tests still fail" if name == "tests" else "the new file still has problems"
        added = []
        if st["rounds"] > limit:
            added.append(store.add(self.lt.goal_id, "ask", f"Tell the user {what} after {limit} rounds of fixes, show what is wrong, and ask how to go on", after=step))
        else:
            gap = 1
            if st["rounds"] >= 2:
                added.append(store.add(self.lt.goal_id, "understand", f"Work out why {what} after the last fix: compare what the check shows with "
                                       "what the last change did; name the place that is still wrong", after=step, offset=1))
                gap = 2
            added.append(store.add(self.lt.goal_id, "change", "Fix what still fails (the failing lines are in the result above)" if name == "tests"
                                   else "Fix the new file: what the check found is in the result above", after=step, offset=gap))
            again = store.add(self.lt.goal_id, "check", step["title"] if name != "tests" else "Run the tests again", after=step, offset=gap + 1)
            added.append(again)
            st["app"][str(again)] = name
            st.setdefault("rules", {})[str(again)] = {"fail": "repair"}
        if part is not None:
            for task_id in added:
                st["of"][str(task_id)] = part
        self._dsave(st)
        tasktree.advance(self.lt.goal_id)

    def _act_not_found(self, step: dict, name: str, note: str, st: dict) -> None:
        """A find step came back with no places: the answer is "not found". The model's other steps go; app steps stay."""
        for s in self.steps():
            if not s["done"] and not st.get("app", {}).get(str(s["id"])):
                store.close(s, store.DROPPED + "nothing was found", "", "dropped")
        tasktree.advance(self.lt.goal_id)

    def _project_command(self, args: dict) -> str:
        """The model asks the app to run one by name."""
        name = str(args.get("name") or "").strip().lower()
        known = self._commands()
        if name not in known:
            raise NotRun(f"No project command called '{name}'. Known: {', '.join(known) or 'none'}.")
        now = self.now() or {"id": None}
        args = [str(a) for a in (args.get("args") or [])][:6] if isinstance(args.get("args"), list) else []
        if args and not known[name].get("args"):
            raise NotRun(f"The {name} command takes no words after it. Call it with the name only.")
        if any(not re.fullmatch(r"[\w.\-:=/+@]{1,80}", a) for a in args):
            raise NotRun("args may hold only plain words (letters, digits and . - _ : = / + @), one per entry.")
        ok, out = projcmds.run(known[name], args or projcmds.extra_args(name, self.message))
        if now.get("id"):
            number = self.count() + 1
            store.call(self.lt.goal_id, now["id"], self.chat, number, "project_command", " ".join([name, *args]), f"pc:{name}:{number}", f"run {name}",
                       ok, name in ("reset", "install", "remove", "set"), out[:600])
            store.keep(self.chat, number, "run", rails.run_note(name, ok, out))
        tail = ("" if ok else "\nNEXT (from the app): this action cannot be done this way; the answer above says why. Do not look for a "
                "way around it (no reading or changing the project's code to force it). Do the OTHER actions of this step, then call "
                "done and say which action could not be done and why.")   # 12-20 bench 041 op_unknown r2: looked at KNOWN 5x
        return f"ran {projcmds.shown(known[name], args)}: {'worked' if ok else 'FAILED'}\n{out}{tail}"

    # ---------- moves ----------
    def _look(self, args: dict) -> str:
        """LOCATE + GATHER in one call (moves.look); recorded like any call so the step's count and the run report see it."""
        words = args.get("words") if isinstance(args.get("words"), list) else [args.get("words")] if args.get("words") else []
        names = args.get("names") if isinstance(args.get("names"), list) else [args.get("names")] if args.get("names") else []
        root = self._proot()
        if root and not self._may_read(root):
            raise NotRun(f"{root} is not one of the folders the app may use (Settings). Ask the user to add it.")
        out = moves.look(root, [str(w) for w in words], [str(n) for n in names], int(self.opt("drive.whole")))
        now = self.now()
        if now:
            number = self.count() + 1
            what = ", ".join(map(str, words + names))[:200] or "(file list)"
            store.call(self.lt.goal_id, now["id"], self.chat, number, "look", what, f"look:{what}", "find", not out.startswith("NOT RUN"), False, out[:600])
        return out

    def _table(self, args: dict) -> str:
        """The app computes a figure from a CSV (moves.table); recorded like any call."""
        root = self._proot()
        if root and not self._may_read(root):
            raise NotRun(f"{root} is not one of the folders the app may use (Settings).")
        where = args.get("where") if isinstance(args.get("where"), dict) else {}
        out = moves.table(root, str(args.get("file") or ""), where, str(args.get("group_by") or ""), str(args.get("op") or "count"),
                          str(args.get("col") or ""), str(args.get("sort") or "desc"), int(args.get("limit") or 20))
        now = self.now()
        if now:
            number = self.count() + 1
            what = f"{args.get('op') or 'count'} {args.get('col') or ''} {args.get('group_by') or ''} {where or ''}".strip()[:200]
            store.call(self.lt.goal_id, now["id"], self.chat, number, "table", what, f"table:{what}", "compute", not out.startswith("NOT RUN"), False, out[:600])
        return out

    def _may_read(self, root: str) -> bool:
        """look reads only inside the folders the user allowed (settings "folders", or any folder if that is on)."""
        st = self._settings()
        if st.get("any_folder"):
            return True
        listed = [str(f) for f in st.get("folders") or [] if str(f).strip()]
        if not listed:
            return True                                   # nothing listed: the app's default folder rules apply elsewhere too
        here = Path(root).expanduser().resolve()
        for f in listed:
            top = Path(f).expanduser().resolve()
            if here == top or top in here.parents:
                return True
        return False

    def _to_make(self, path: str) -> bool:
        """The path is a file this job makes (named in the request as its output)."""
        name = str(path or "").replace("\\", "/").lower().strip()
        if not name:
            return False
        made = self._dstate().get("made") or []
        folders = {m.rsplit("/", 1)[0] for m in made if "/" in m}  # 12-20 chain3: "docs" (the folder docs/LOANS.md goes in)
        name = name.rstrip("/")
        return any(name == m or name.endswith("/" + m) or m.endswith("/" + name) for m in made) or any(
            name == f or name.endswith("/" + f) for f in folders)

    # ---------- the model closes a step ----------
    def _done(self, args: dict) -> str:
        now = self.now()
        if not now:
            return "All steps are done. Write the answer to the user now."
        answer = str(args.get("answer") or "").strip()
        said_now = next((str(m.get("content") or "") for m in reversed(self.history) if m.get("role") == "assistant"), "")
        if now["kind"] == "ask" and len(said_now.strip()) > 40:   # 12-20 draft_message: it wrote to the user AND called done, 11x
            return "Your message is shown to the user. Stop now: no more text and no tool. The user's answer opens the next step."
        if now["kind"] == "ask":                      # 12-20 rename r1: the model "answered" its own question with done and went on
            raise NotRun("This step asks the USER. Write the question to the user in plain words now and stop (no tool). "
                         "The user's answer opens the next step.")
        items = args.get("items") if isinstance(args.get("items"), list) else []
        bad, good, notes = [], [], []
        st_web = bool(self._dstate().get("web"))
        split = []
        for it in items:                              # 12-20 advise: "file": "tests/a.py, tests/b.py" = one item per file
            if isinstance(it, dict) and "," in str(it.get("file") or ""):
                split += [dict(it, file=f.strip()) for f in str(it["file"]).split(",") if f.strip()]
            else:
                split.append(it)
        for it in split:
            if not isinstance(it, dict):
                continue
            path, line, what = str(it.get("file") or ""), it.get("line"), str(it.get("what") or "")
            if (path.strip().lower() in ("", "(none)", "none", "n/a", "-", "null")   # 12-20 rename: a finding with no file
                    or (path.strip().startswith("(") and path.strip().endswith(")"))       # 12-20 advise: "(no CLI/main)"
                    or (" " in path.strip() and not re.search(r"[\\/.]", path))):     # words, not a path
                if what or path.strip():
                    notes.append(" ".join(x for x in (path.strip(" ()") if path.strip().lower() not in ("none", "(none)", "n/a", "-", "null") else "", what) if x))
                continue
            full = self._full_path(path)
            if not full and self._full_path(path, folder=True):     # a folder is a fine place to name; any line number is dropped
                good.append({"file": self._full_path(path, folder=True), "line": 0, "what": what, "step": now["n"]})
                continue                              # a folder is a fine place to name (no line)
            if not full and self._to_make(path):       # 12-20: find named the file a later step makes -> "no such file" confused it
                good.append({"file": path, "line": 0, "what": (what + " (not there yet: a later step makes it)").strip(), "step": now["n"]})
                continue
            if not full and st_web and (_URL.match(path) or re.match(r"^(?:www\.)?[\w-]+(?:\.[\w-]+)+/", path + "/")
                                       and not Path(path).suffix.lower() in (".py", ".md", ".txt", ".json", ".csv")):
                notes.append(f"{path}: {what}".strip(": "))          # 12-20 web_latest: page addresses refused as "no such file"
                continue
            if not full and path.strip() and path.strip().replace("\\", "/").lower() in str(self._dstate().get("earlier") or "").replace("\\", "/").lower():
                notes.append(f"{path}: named by an earlier result, not there any more (checked by the app)")   # 12-20 item 2
                continue
            if not full and _ABSENT.search(what):    # 12-20 advise: "shelf.json: not there" is a finding, and it is right
                notes.append(f"{path}: not in the project (checked by the app)")
                continue
            if not full:
                bad.append(f"{path}: no such file" + (" (it is a folder: give no line for it)" if self._full_path(path, folder=True) else ""))
                continue
            try:
                count = len(Path(full).read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError:
                count = 0
            if line and not (isinstance(line, int) and 1 <= line <= count):
                bad.append(f"{path} has {count} lines, not line {line}")
                continue
            text_now = Path(full).read_text(encoding="utf-8", errors="replace") if count else ""
            wrong = [q for q in _QUOTED.findall(what) if len(q.strip()) >= 8 and " ".join(q.split()) not in " ".join(text_now.split())]
            if wrong:                                 # EXTRACT check: quoted text must be in the file; kept, but marked
                what += f" (UNVERIFIED: the quoted text is not in the file word for word: {wrong[0][:60]})"
            good.append({"file": full, "line": line if isinstance(line, int) else 0, "what": what, "step": now["n"]})
        st0 = self._dstate()
        if st0.get("web") and now["kind"] in ("web", "understand", "decide", "write"):
            unseen = self._unseen_urls(answer)
            if unseen and store.refuse(now["id"]) <= int(self.opt("plan.no")):   # 12-20 user: verify; no addresses from memory
                raise NotRun("These addresses were not in any search result or page in this job: " + ", ".join(unseen[:5])
                             + ". Cite only pages you saw: open them with web_fetch, or leave them out. Then call done again.")
        if bad and store.refuse(now["id"]) <= int(self.opt("plan.no")):
            raise NotRun("Not kept yet: " + "; ".join(bad) + ". Check the file names and line numbers (read the file), then call done again.")
        if (not good and jobs.rule(self._dstate().get("rules", {}).get(str(now["id"]), {}), "empty") != "next"
                and args.get("already_right") is not True and not self._says_nothing(answer)):
            good = self._places_in(answer, now["n"])   # 12-21: the place stood in the answer, not in items, and the whole job was dropped as "not found"
            if not good and store.refuse(now["id"]) <= 1:
                raise NotRun("Name the places: call done again with items (file, line, what is there), one per place. If you looked and it is not there, "
                             "say in answer: not found, and where you looked.")
        right = self._already(now, args, answer, good)
        if right:
            return right
        sure, more = "high", ""
        acted = any(c["tool"] == "project_command" and c["ok"] and c["changed"] for c in store.calls(now["id"]))
        if (now["kind"] in ("change", "write") and not acted and not kinds.enough(now["kind"], store.calls(now["id"]))
                and not self._done_earlier(now, answer, good)):
            if store.refuse(now["id"]) <= int(self.opt("plan.no")):
                raise NotRun(f"Step {now['n']} stays open: no file was changed in it yet. " + (
                    "Carry out the actions with project_command first, then call done." if self._job_of(now) == "operate" else
                    "Make the change with edit_file / write_file first, then call done. If nothing has to change because it is already as the user "
                    "wants: call done with already_right true and items (file, line, what is there)."))
            sure = "unverified"                       # 12-21: said done three times with nothing changed, and it counted as sure
            answer = f"NOTHING WAS CHANGED in this step (checked by the app). The model said: {answer}"
        elif now["kind"] in ("change", "write"):
            missed = self._other_file(now)
            if missed and store.refuse(now["id"]) <= int(self.opt("plan.no")):
                raise NotRun(f"This step is about {missed}, and {missed} was not changed in this job. Make that change, then call done. "
                             "If it needs none: done with already_right true and items (file, line, what is there).")
            sure = "unverified" if missed else sure
            self._loose_ends(now)
        if self._shows_bug(now) and sure == "high":
            more, sure = self._proves(now, answer)
        if self._sample_of(now):
            sure = self._keep_sample(now, self._sample_of(now))
        if len(answer) < 3 and not good:
            raise NotRun("answer is empty: write what you found or did in this step.")
        st = self._dstate()
        st.setdefault("found", []).extend(good)
        self._dsave(st)
        if notes:
            answer += "\n" + "\n".join(f"- {n}" for n in notes)
        text = answer + ("\n" + "\n".join(f"- {g['file']}" + (f" line {g['line']}" if g["line"] else "") + f": {g['what']}" for g in good) if good else "")
        said = self.close(now, text + (f"\n{more}" if more else ""), "", sure) + (f"\n{more}" if more else "")
        job_text = store.message(self.lt.goal_id) if self.mine else self.message
        installs = bool(_INSTALLS.search(job_text or "")) and str(self.opt("plan.pick")) != "install"   # 12-20 user 19:52: ask before installing
        if (self._decision(now) and str(args.get("choice") or "") == "user" and _DELEGATED.search(job_text or "")
                and not installs and store.refuse(now["id"]) <= 1):
            raise NotRun("The user asked YOU to pick the best one (\"" + _DELEGATED.search(job_text)[0] + "\"). Pick the one that fits "
                         "best for what they asked, say why and what the others are better at, and call done with choice clear. "
                         "Use choice user only if picking needs something only the user knows (money, an account, their taste).")
        if self._decision(now) and (str(args.get("choice") or "") == "user" or installs):   # a decision point: the user picks
            store.add(self.lt.goal_id, "ask", ASK_PICK, after=now)
            tasktree.advance(self.lt.goal_id)
            said += "\nThe app asks the user to choose."
        for n in list(self.pending):
            self.pending.pop(n, None)
        if not good and jobs.rule(st.get("rules", {}).get(str(now["id"]), {}), "empty") != "next":
            self._act_not_found(now, "", "", st)
            nxt = self.now()
            said += ("\nNothing was found, so the app drops the steps that would build on it. " +
                     (f"NOW: {board.step_line(nxt)}" if nxt else "All steps are done. Write the answer to the user now: say what was not found and where you looked."))
        return said

    def _job_of(self, step: dict) -> str:
        """The job this step belongs to (in a recipe each part has its own: research -> operate)."""
        st = self._dstate()
        i = (st.get("of") or {}).get(str(step["id"]))
        if st.get("parts") and i is not None and i < len(st["parts"]):
            return st["parts"][i]["job"]
        return (st.get("jobs") or {}).get(str(step["id"])) or st.get("flow") or ""

    def _decision(self, step: dict) -> bool:
        """The decide step that weighs options (the only one where choice counts)."""
        if (self._dstate().get("pieces") or {}).get(str(step["id"]), {}).get("piece") == "choose":
            return True
        return step["kind"] == "decide" and "clearly best" in str(step.get("title") or "")

    def _project_id(self):
        try:
            got = projects.of_goal(self.lt.goal_id)
            return got["id"] if got else None
        except Exception:
            return None

    def _scope(self) -> str:
        from .. import promptbuild
        return "bench" if promptbuild.bench_running(self.lt) else ""

    def _built(self) -> str:
        """What this job made that did not exist before: where, which files, how it is used, do its tests pass. "" = nothing new."""
        if not self.mine:
            return ""
        new = [p for p, how in before.state(self.lt.goal_id).items() if how == "new" and Path(p).is_file()]
        code = [p for p in new if toolkit.is_code(p) and not asks.tests_written([p])]
        if not code:
            return ""
        root = Path(self._proot() or Path(code[0]).parent)
        readme = next((p for p in new if Path(p).name.lower().startswith("readme")), "")
        use = ""
        if readme:                                    # the commands in the README are the shortest true word on how it is used
            lines = [x.strip() for x in Path(readme).read_text(encoding="utf-8", errors="replace").splitlines()]
            use = "; ".join([x for x in lines if re.match(r"(?:\$ |> )?(?:python|py|npm|node|cargo|go) ", x)][:6])
        tests = [c for c in store.job_calls(self.lt.goal_id) if c["tool"] == "project_command" and str(c["what"]).startswith("tests")]
        return (f"Built in {root}: " + ", ".join(self._rel(p) for p in new[:12]) + "." + (f" Used with: {use[:500]}." if use else "")
                + (f" Its tests {'pass' if tests[-1]['ok'] else 'FAILED at the end'}." if tests else ""))

    def _piece_findings(self, st: dict) -> list[dict]:
        """In a chain of pieces: the steps whose results are worth keeping; the last one is the outcome (a choice before checked facts)."""
        rank = {"search_web": 0, "explain": 1, "check_facts": 2, "deep_research": 2, "choose": 3}
        rows = []
        for s in self.steps():
            piece = (st.get("pieces") or {}).get(str(s["id"]), {}).get("piece", "")
            job = (st.get("jobs") or {}).get(str(s["id"]), "")
            level = rank.get(piece, 3 if job in results.KINDS and s["kind"] in ("understand", "decide") else -1)
            if level >= 0 and s["done"] and s["sure"] not in ("dropped",) and len(str(s["answer"] or "")) > 20:
                rows.append((level, s["n"], s))
        rows.sort(key=lambda r: r[:2])
        return [r[2] for r in rows] if any(r[0] for r in rows) or rows else []

    def save_result(self) -> str:
        """At the end of a job that found something out: one card (results.py). Its outcome = what the closing steps said."""
        st = self._dstate()
        if st.get("saved"):
            return ""
        kinds_here = [p["job"] for p in st.get("parts") or []] or [st.get("flow") or ""]
        job = next((k for k in kinds_here if k in results.KINDS), "")
        found = self._piece_findings(st) if st.get("flow") == "pieces" else []
        if found:
            job = "research"
        built = self._built()
        if built:
            results.save("built", store.message(self.lt.goal_id) or self.message, built, [], self._project_id(), self._scope())
        if not job:
            if built:
                st["saved"] = -1
                self._dsave(st)
            return "What was built is kept for later jobs." if built else ""
        steps = [x for x in self.steps() if x["done"] and x["sure"] != "dropped"]
        # 12-20: the card is the outcome only (the decide answer, else the last understand), never the step chatter; a choice the
        # user already made at an ask step comes along
        decided = [x for x in steps if x["kind"] in ("understand", "decide")][1:] or [x for x in steps if x["kind"] in ("understand", "decide")]
        decided = found or decided
        chose = [x for x in steps if x["kind"] == "ask" and "The user answered:" in str(x["answer"] or "")]
        answer = str(decided[-1]["answer"] if decided else "").strip()
        if chose:
            answer += "\nuser chose: " + str(chose[-1]["answer"]).split("The user answered:", 1)[1].strip()[:600]
        if st.get("research") and st["research"]["file"] not in answer:
            answer = f"Full report with every quote: {st['research']['file']}\n{answer}"
        sources = [u.rstrip(".") for x in steps for u in _URL.findall(str(x.get("answer") or ""))]
        sources += sorted({str(f["file"]) for f in st.get("found") or [] if f.get("file")})
        new = results.save(job, store.message(self.lt.goal_id) or self.message, answer, sources, self._project_id(), self._scope())
        st["saved"] = new
        self._dsave(st)
        return f"Result kept for later jobs (#{new})." if new else ""

    def _fields(self, now: dict) -> str:
        """What done must hold, worded for this kind of job (12-20: a research decision is not "files, functions, tests")."""
        if self._dstate().get("web") and self._decision(now):
            return ("answer: the pick and why, or the options with their trade-offs, with the address for each fact. "
                    "choice: clear (one is clearly best) or user (the user must choose).")
        if self._job_of(now) == "app" and now["kind"] == "decide":
            return "answer: one line per setting or memory, in the form the task shows (set <key> = <value>, remember: ..., forget #<id>)."
        if self._sample_of(now):
            return "answer: the command you ran and what each part of its output means (the app keeps the output itself)."
        if now["kind"] == "find" and self._job_of(now) in ("fix", "change", "feature"):
            return flows.FIELDS["find"] + " If nothing has to change because it is already as the user wants: already_right true, items = the places you checked."
        if self._dstate().get("web") and now["kind"] == "decide":
            return "answer: the questions, one per line, each with what you believe now (marked from memory, not checked yet)."
        if self._dstate().get("web") and now["kind"] == "understand":
            return "answer: each fact marked checked / one source / from memory only, with addresses; disagreements named."
        return flows.FIELDS.get(now["kind"], "answer: the result.")

    def _after(self, now: dict) -> str:
        if self._dstate().get("web") and self._decision(now):
            later = [s for s in store.steps(self.lt.goal_id) if not s["done"] and s["id"] != now["id"]]
            return ("AFTER DONE: the app keeps it and opens the next step." if later else
                    "AFTER DONE: with choice user the app asks the user; else you write the answer to the user.")
        if now["kind"] == "write":
            app = self._dstate().get("app", {})
            tests = any(not s["done"] and app.get(str(s["id"]), "").startswith("tests") for s in self.steps() if s["id"] != now["id"])
            if self._shows_bug(now):
                return "AFTER DONE: the app runs the new test. It must FAIL now, because the code is not fixed yet; the fix is the next step."
            return AFTER["write"] + (" The tests run in a later step." if tests else "")
        return AFTER.get(now["kind"], "AFTER DONE: the app opens the next step.")

    def _unseen_urls(self, text: str) -> list[str]:
        """Addresses in the text that no web tool answer (or call) of this chat showed: made up or from memory."""
        cited = [u.rstrip(".") for u in _URL.findall(str(text or ""))]
        if not cited:
            return []
        seen = " ".join(str(m.get("content") or "") for m in self.history if m.get("role") == "tool")
        seen += " ".join(tc["function"].get("arguments") or "" for m in self.history if m.get("role") == "assistant"
                         for tc in m.get("tool_calls") or [] if tc["function"]["name"] in ("web_fetch", "web_search"))
        norm = lambda u: re.sub(r"^https?://(www\.)?", "", u).rstrip("/").lower()
        have = {norm(u) for u in _URL.findall(seen)}
        return [u for u in dict.fromkeys(cited) if norm(u) not in have and not any(h.startswith(norm(u)) for h in have)]

    def _files(self) -> set[str]:
        """The project's files (relative), without caches; to see what a test run leaves behind."""
        root = Path(self._proot() or "")
        if not self._proot() or not root.is_dir():
            return set()
        skip = {"__pycache__", ".trash", ".git", ".pytest_cache"}
        return {p.relative_to(root).as_posix() for p in root.rglob("*")
                if p.is_file() and not skip & set(p.relative_to(root).parts) and p.suffix != ".pyc"}

    def _tests_written(self, now: dict) -> list[str]:
        """A "write tests" step whose tests an earlier step of the job already wrote (edits under tests/ that worked)."""
        if now.get("kind") != "write" or not str(now.get("title") or "").lower().startswith("write tests"):
            return []
        if store.calls(now["id"]):
            return []
        found = []
        for c in store.job_calls(self.lt.goal_id):
            path = str(c["what"]).strip().replace("\\", "/")
            if (c["task_id"] != now["id"] and c["ok"] and c["tool"] in ("edit_file", "write_file")
                    and ("/tests/" in "/" + path.lower() or Path(path).name.lower().startswith("test_")) and self._full_path(path)):
                if Path(path).name not in found:
                    found.append(Path(path).name)
        return found

    def _done_earlier(self, now: dict, answer: str, good: list[dict]) -> bool:
        """The work of this step was already done in an earlier step of the job (the model wrote the test or the doc along with the
        code): a file the answer names was changed then and is there now. Bench 12-19: 2-4 wasted refusals per feature run."""
        named = answer.replace("\\", "/").lower() + " " + " ".join(g["file"].replace("\\", "/").lower() for g in good)
        for c in store.job_calls(self.lt.goal_id):
            if c["task_id"] == now["id"] or not c["ok"] or c["tool"] not in ("edit_file", "write_file"):
                continue
            path = str(c["what"]).strip()
            name = Path(path).name.lower()
            if name and name in named and self._full_path(path):
                return True
        return False

    def _stuck(self, args: dict) -> str:
        now = self.now()
        why = " ".join(str(args.get("why") or "").split())[:600] or "(no reason given)"
        if not now:
            return "All steps are done. Write the answer to the user now."
        if (len(why) < 12 or re.fullmatch(r"\W*(?:n/?a|none|nothing|placeholder|n/a placeholder|-|\?|\.)\W*", why, re.I)) \
                and store.refuse(now["id"]) <= int(self.opt("plan.no")) + 2:   # 12-20 bench 038: stuck "n/a" = it wanted a tool it no longer has
            raise NotRun("stuck needs a real reason, and there is none here. If you wanted to open more pages: this step has had "
                         "its pages. Call done now with what you found; say what stays unchecked.")
        if args.get("wrong_plan") is True or _WRONG_PLAN.search(why):
            said = self._replan(now, why)
            if said:
                return said
        if _NOT_STUCK.search(why):                    # 12-19 reserve r2: "Not stuck, I have enough": stuck as a way to keep looking
            raise NotRun("You say you are not stuck. Call done now with what you found (answer + items); the next step comes after that.")
        if (now["kind"] in ("web", "understand", "decide", "write") and self._dstate().get("web") and not _REAL_CHOICE.search(why)
                and any(c["tool"] in ("web_search", "web_fetch") and c["ok"] for c in store.job_calls(self.lt.goal_id))
                and store.refuse(now["id"]) <= int(self.opt("plan.no"))):
            raise NotRun("Not a reason to stop (bench 12-20: research ended waiting for a user who had nothing to decide). Pages that "
                         "fail or come back cut short are normal: use what you already have (a fact from a search result counts, as "
                         "one source), or open another page from the results. Don't ask whether to keep going: keep going, then call "
                         "done with what you found and say what you could not check. Call stuck only when the USER must choose "
                         "something (cost, installing, between options) or nothing at all was found.")
        if now["kind"] in ("web", "understand") and self._dstate().get("web") and not _REAL_CHOICE.search(why):
            # 12-20 bench 038: refused twice, it called stuck a third time to get more time. Not a question for the user: the step
            # closes with what it has, the open points go along, and the next steps (check facts, decide) say what stays unchecked
            self.close(now, f"Closed by the app with what was found so far. Still open (say so in the answer): {why}", "", "unverified", by_app=True)
            tasktree.advance(self.lt.goal_id)
            nxt = self.now()
            return f"Noted: the open points go into the answer as not checked. NOW: {board.step_line(nxt)}" if nxt else "Noted."
        self.close(now, f"STUCK: {why}", "", "unverified")
        store.add(self.lt.goal_id, "ask", f"Ask the user how to go on: {why}", after=now)
        tasktree.advance(self.lt.goal_id)
        nxt = self.now()
        return f"Noted. The app asks the user. NOW: {board.step_line(nxt)}" if nxt else "Noted."

    def _full_path(self, path: str, folder: bool = False) -> str:
        if not path:
            return ""
        p = Path(path)
        above = projects.folder(self.lt) if self._proot() else ""          # 12-21 use_tool: "real/tally/sample.txt" is right from the project's folder
        for cand in ([p] if p.is_absolute() else []) + ([Path(self._proot()) / path] if self._proot() else []) + ([Path(above) / path] if above else []):
            try:
                if (cand.is_dir() if folder else cand.is_file()):
                    return str(cand)
            except OSError:
                pass
        return ""

    # ---------- the note ----------
    def _known(self) -> str:
        """The places earlier steps found, as they are in the files NOW (live snippets: small, current, never stale).
        A small file is shown whole once; in a big one, a few lines around each place."""
        by_file: dict[str, list[dict]] = {}
        for f in self._dstate().get("found", [])[-16:]:
            by_file.setdefault(f["file"], []).append(f)
        out = []
        for path, found in by_file.items():
            try:
                lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            what = "; ".join(f"step {f['step']}" + (f" line {f['line']}" if f.get("line") else "") + f": {f['what']}" for f in found if f.get("what"))
            if len(lines) <= int(self.opt("drive.whole")):
                spans = [(1, len(lines))]
            else:
                spans = sorted({(max(1, f["line"] - 4), min(len(lines), f["line"] + 4)) for f in found if f.get("line")}) or [(1, min(len(lines), 40))]
            body = "\n...\n".join("\n".join(f"{i}| {lines[i - 1]}" for i in range(lo, hi + 1)) for lo, hi in spans)
            out.append(f"{path} as it is now" + (f" (found: {what})" if what else "") + f":\n{body}")
        return "\n\n".join(out)

    def _dnote(self) -> str:
        now, steps = self.now(), self.steps()
        st = self._dstate()
        app = st.get("app", {})
        job = store.message(self.lt.goal_id) if self.mine else self.message
        parts = [f"{board.APP} (From the app. The user did not type this.)", f"JOB: {board._short(job, 900)}"]
        if st.get("follows"):
            old = st["follows"]
            parts.append(f"BEFORE THIS (same chat; \"it\", \"that\", \"the other one\" in JOB speak of this): the user asked: {board._short(old['message'], 500)}"
                         + (f"\nFiles changed then: {', '.join(self._rel(p) for p in old['files'][:8])}" if old.get("files") else ""))
        rows, part_of, last = [], st.get("of", {}), None
        for s in steps:
            i = part_of.get(str(s["id"]))
            if st.get("parts") and i is not None and i != last:
                rows.append(f"-- job {i + 1} of {len(st['parts'])}: {st['parts'][i]['job']}: {board._short(st['parts'][i]['ask'], 160)}")
                last = i
            mark = board.ended(s) if s["done"] else "HERE" if now and s["id"] == now["id"] else "    "
            rows.append(f"{s['n']}. [{mark}] {s['kind']}: {board._short(s['title'], 200)}" + (" (the app does this)" if app.get(str(s["id"])) else ""))
        parts.append("PLAN\n" + "\n".join(rows))
        if st.get("flow") == "app" or any(p.get("job") == "app" for p in st.get("parts") or []):   # 12-20 App job
            decide, _reply = _app_answers(self)
            if not decide:
                parts.append("APP SETTINGS (key: group / name = value now (values it takes))\n" + appjob.listing(appjob.read_settings(self.base)))
            elif not any(s["done"] and s["kind"] == "check" for s in steps):   # 12-21: after the change it read "9 -> 9"
                lines, bad = appjob.plan_of(appjob.wanted(decide), appjob.read_settings(self.base))
                parts.append("THE CHANGE (the app makes it after the user's yes; show it to the user as it is)\n"
                             + "\n".join(lines or ["(nothing the app knows)"]) + "".join(f"\ncannot: {b}" for b in bad))
        if st.get("earlier"):
            parts.append("EARLIER RESULTS (saved by the app from finished jobs, with their dates; use them, and check again on the web "
                         "what may have changed since: versions, prices, tools)\n" + st["earlier"])
        if st.get("samples") and now and now["kind"] in ("decide", "change", "write", "understand"):
            parts.append(samples.shown(st["samples"]))
        known = self._known()
        if known:
            parts.append("WHAT IS KNOWN (current text of the places found so far)\n" + known)
        if now:
            tools = [s["function"]["name"] for s in self._offer() if s["function"]["name"] not in ("done", "stuck")]
            calls = [c for c in store.calls(now["id"]) if c["tool"] not in ("done", "stuck")]
            i = st.get("of", {}).get(str(now["id"]))
            inside = []
            if st.get("parts") and i is not None:
                inside.append(f"THIS JOB: {i + 1} of {len(st['parts'])} ({st['parts'][i]['job']}): {board._short(st['parts'][i]['ask'], 200)}")
                if i + 1 < len(st["parts"]):
                    inside.append(f"AFTER THIS JOB: job {i + 2} ({st['parts'][i + 1]['job']}): {board._short(st['parts'][i + 1]['ask'], 200)}. "
                                  "The app starts it; results of this job stay above for it.")
            lines = inside + [f"YOU ARE HERE: step {now['n']} of {len(steps)} ({now['kind']})",
                     f"YOUR TASK NOW: {now['title']}. {TASK.get(now['kind'], '')}",
                     *self._piece_lines(now),
                     "TOOLS FOR THIS STEP: " + (", ".join(tools) or "none needed"),
                     ("WHEN DONE: nothing to call. Write it to the user and stop; the app waits for their answer." if now["kind"] == "ask" else
                      "WHEN DONE: call done. " + self._fields(now) + " If it cannot be done as planned: call stuck with why."),
                     self._after(now)]
            later = [s for s in steps if not s["done"] and s["id"] != now["id"]]
            if later:
                lines.append(f"NEXT STEP: {later[0]['n']}. {later[0]['kind']}: {board._short(later[0]['title'], 160)}"
                             + (" (the app does this)" if app.get(str(later[0]["id"])) else ""))
            if now["kind"] == "web":
                n = self._looks(now)
                lines.append(f"CALLS IN THIS STEP: {n} (a web step usually needs 4-{WEB_BUDGET}: searches plus pages opened)." + (
                    (" web_search and web_fetch are CLOSED for this step now (the app took them away): call done with what you "
                     "found and name in the answer what stays unchecked; the next steps check facts and may open a page."
                     if n >= WEB_MAX else " That is enough: call done with what you found." if n >= WEB_BUDGET else "")))
            if now["kind"] in ("find", "understand", "decide"):
                n = self._looks(now)
                lines.append(f"CALLS IN THIS STEP: {n} (a {now['kind']} step usually needs " + ("0" if now["kind"] in ("understand", "decide") else "2")
                             + f"-{flows.LOOK_BUDGET})." + (
                    " That is enough looking: call done with what you found, or stuck if it is not there." if n >= flows.LOOK_BUDGET else ""))
            if st.get("missing"):
                lines.append("NOT THERE (checked by the app): " + ", ".join(st["missing"]) + ". Do not search for these again.")
            if str(now["id"]) in st.get("hints", {}):
                lines.append(st["hints"][str(now["id"])])
            for fact in st.get("facts") or []:
                lines.append("FACT (checked by the app): " + fact)
            if calls:
                lines.append("DONE IN THIS STEP: " + "; ".join(f"call {c['number']} {c['tool']} {board._short(c['what'], 70)} {'ok' if c['ok'] else 'FAILED'}" for c in calls[-8:]))
            parts.append("\n".join(lines))
        else:
            parts.append("All steps are done. NEXT: write the answer to the user: what they asked to be told, in plain words, from the step results above. "
                         "Do not list commands, test output or changed files: the app adds those facts under your answer. No more tools."
                         + (" Give the source address for each fact (from the step results)." if st.get("web") else ""))
            asked = [p["text"] for p in clauses.split(job)]
            if len(asked) > 2 and st.get("flow") not in ("app", "communicate"):
                parts.append("THE USER ASKED FOR (say for each what came of it):\n" + "\n".join(f"- {board._short(a, 160)}" for a in asked[:8]))
            weak = [f"step {s['n']} ({board._short(s['title'], 120)}): {board._short(s['answer'], 200)}" for s in steps if s["sure"] == "unverified"]
            if weak:
                parts.append("NOT DONE OR NOT PROVEN (tell the user plainly):\n" + "\n".join(f"- {w}" for w in weak[:6]))
            if any(s["sure"] == "dropped" and "nothing was found" in str(s.get("answer") or "") for s in steps):
                parts.append("NOTHING WAS FOUND (the app dropped the steps that would build on it): say so plainly, say where you looked, do not guess.")
        if self.extra:
            parts.append(self.extra.strip())
        return "\n\n".join(parts)

    # ---------- the end ----------
    def _dending(self, text: str) -> tuple[str, str]:
        """The model stopped talking. All done: the app adds the facts. The user is asked something: their turn. Else: back to the task."""
        try:
            self._drive()
        except Exception:
            pass
        now = self.now()
        if not now:
            if getattr(self, "_told", False):
                return "", ""
            more = self._not_written(text)
            if more:
                return more, ""
            self._told = True
            return "", self._facts()
        asks = (text.rstrip().endswith("?") or "?" in text[-200:])
        if now["kind"] == "ask" or asks:
            if now["kind"] == "ask":
                self.close(now, f"Asked the user: {board._short(text, 600)}", "", "high", by_app=True)
            db.set_setting(f"asked:{self.chat}", str(self.lt.goal_id))
            weak = any(s["sure"] == "unverified" and s["kind"] in ("change", "write") for s in self.steps())
            return "", self._facts() if weak or "rounds of fixes" in now["title"] else ""   # 12-21: "Everything is done." stood there alone, with nothing written
        self.nudged += 1
        if self.nudged > 2:
            return "", f"\n\nNot finished: step {now['n']}, {now['title'][:160]}. Say \"continue\" to go on."
        return (f"[check] From the app, not the user. Step {now['n']} is still open. YOUR TASK NOW: {now['title']}. "
                f"When it is done, call done ({self._fields(now).rstrip('.')}). If it cannot be done: call stuck with why."), ""

    def stopped(self) -> str:
        """The app ends the reply itself (the model went in circles): what is open, and the facts."""
        if not self.driver or not self.mine or getattr(self, "_told", False):
            return ""
        now = self.now()
        return (f"\n\nNot finished: step {now['n']}, {now['title'][:160]}. Say \"continue\" to go on." if now else "") + self._facts()

    def _edited(self) -> list[str]:
        return [str(c["what"]).strip() for c in store.job_calls(self.lt.goal_id) if c["ok"] and c["tool"] in ("write_file", "edit_file")]

    def _not_written(self, text: str) -> str:
        """All steps are done, but a file the user asked for was not written in this job: one write step for it, once (12-21)."""
        st = self._dstate()
        if not self.mine or st.get("asks_reopen") or st.get("missing") or jobs.planner.hands_off(self.message or ""):
            return ""
        if st.get("flow") in ("app", "communicate", "operate") or any("nothing was found" in str(s["answer"] or "")[:80] for s in self.steps()):
            return ""
        asked = store.message(self.lt.goal_id) or self.message
        tried = " ".join(str(s["title"]) for s in self.steps() if s["kind"] == "write" and s["done"] and s["sure"] == "unverified")
        left = [f for f in asks.missing(asked, self._proot(), self._edited()) if not self._already_there(f) and f not in tried]
        if not left and st.get("flow") in ("fix", "change", "feature") and "a test" in self._not_done() and not st.get("already"):
            left = [""]                               # a test was asked for and none was written
        if not left and self._edited() and st.get("flow") in ("fix", "change", "feature", "create", "pieces"):
            loose = asks.claimed(text, self._edited(), self._proot())
            if loose:                                 # 12-21 task money: "README.md documents the new command", and README.md was never touched
                st["asks_reopen"] = 1
                self._dsave(st)
                for name in loose[:2]:
                    store.add(self.lt.goal_id, "write", f"Bring {name} up to date with what this job changed", by_app=True)
                tasktree.advance(self.lt.goal_id)
                return (f"[check] From the app, not the user. Your answer speaks of {', '.join(loose[:2])} as if this job had changed it, but it did not. YOUR TASK NOW: read {loose[0]}; what is "
                        "missing there about this job's changes, add with edit_file, then call done. If it is all there already, call done and say where. After the last step, write your answer again.")
        if not left:
            return ""
        st["asks_reopen"] = 1
        self._dsave(st)
        if left == [""]:
            store.add(self.lt.goal_id, "write", "Write the test(s) the user asked for (their words in JOB say what they must cover)", by_app=True)
            again = store.add(self.lt.goal_id, "check", "Run the tests", by_app=True)
            st.setdefault("app", {})[str(again)] = "tests?"
            st.setdefault("rules", {})[str(again)] = {"fail": "repair"}
            self._dsave(st)
            tasktree.advance(self.lt.goal_id)
            return ("[check] From the app, not the user. The user asked for a test, and this job has not written one yet. The app opened a step for it. YOUR TASK NOW: "
                    "write the test with write_file or edit_file, then call done. After the last step, write your answer again.")
        for name in left[:4]:
            store.add(self.lt.goal_id, "write", f"Write {name} as the user asked", by_app=True)
        tasktree.advance(self.lt.goal_id)
        said = asks.unwritten(text, left)
        return ("[check] From the app, not the user. " + (f"Your answer says {said} was written, but it was not. " if said else "")
                + f"The user asked for {', '.join(left)}, and this job has not written it yet. The app opened a step for it. "
                f"YOUR TASK NOW: Write {left[0]} as the user asked, with write_file, then call done. After the last step, write your answer again.")

    # ---------- the end, facts ----------
    def _facts(self) -> str:
        """Written by the app from its records, under the model's answer: these cannot be wrong."""
        if self._dstate().get("research"):            # the whole report, or where it was written; it has its own source list
            return deepweb.shown(self._dstate()["research"]) + self._facts_lines()
        return self._facts_lines()

    def _facts_lines(self) -> str:
        kept = store.kept(self.lt.goal_id)
        runs = [c for c in kept if c.get("found") == "run"]
        tests = [c for c in runs if c["tool"] == "project_command" and str(c["what"]).startswith("tests")] or [c for c in runs if rails.testlike(c["kept"])]
        reset = [c for c in runs if c["tool"] == "project_command" and str(c["what"]).startswith("reset")]
        lines = ["", "---", "Checked by the app:"]
        lines += self._roadmap_tick()
        lines += self._file_facts()
        left = self._not_done()
        if left:
            lines.append("Asked for, not done: " + "; ".join(left))
        if self._dstate().get("unproven"):
            lines.append(f"Not proven: {self._dstate()['unproven']} passed before the fix too, so it does not show the problem")
        if self._dstate().get("no_sample"):
            lines.append(f"Not checked against real output of {self._dstate()['no_sample']}")
        if tests:
            last = tests[-1]
            got = [l for l in str(last["kept"]).splitlines()[1:] if re.search(r"\b(?:Ran \d+|OK|FAILED|passed|failed|error)|^\s*not ok|^# (?:pass|fail) ", l)]
            lines.append(f"Last test run: {'passed' if last['ok'] else 'FAILED'}" + (f" ({'; '.join(got[-2:])})" if got else ""))
        elif self._dstate().get("untested"):
            lines.append("Not tested: this project has no tests")
        if reset:
            lines.append(f"Reset: {'done' if reset[-1]['ok'] else 'FAILED'}: " + board._short(str(reset[-1]["kept"]).splitlines()[-1] if reset[-1]["kept"] else "", 200))
        pages = list(dict.fromkeys(str(c["what"]).strip() for c in store.job_calls(self.lt.goal_id)
                                   if c["tool"] == "web_fetch" and c["ok"] and _URL.match(str(c["what"]).strip())))
        if pages and not self._dstate().get("research"):   # 12-20 user: a source list under every research answer; bench: sources_cited
            lines.append("Sources (pages the app opened in this job):\n" + "\n".join(f"- {u}" for u in pages[:15]))
        applied = [s for s in self.steps() if s["kind"] == "check" and s["done"] and ("Done by the app:" in str(s["answer"] or "")
                                                                                   or "NOTHING WAS CHANGED" in str(s["answer"] or ""))]
        for said in self._dstate().get("doubted") or []:
            lines.append("Please check yourself (the tests pass, but an extra check of the app still objected): " + said)
        if applied:                                   # App job: what really changed, written by the app (the model once said "done" after a no)
            got = str(applied[-1]["answer"])
            lines.append("Changes: none (you did not say yes)" if "NOTHING WAS CHANGED" in got
                         else "Changes: " + "; ".join(l.strip() for l in got.split("Done by the app:", 1)[1].splitlines() if l.strip())[:400])
        right = [str(s["n"]) for s in self.steps() if str(s["answer"] or "").startswith("ALREADY RIGHT")]
        if right:
            lines.append(f"Already right, nothing changed: step {', '.join(right)}")
        lost = [board._short(s["title"], 100) for s in self.steps() if s["sure"] == "dropped" and s["kind"] in ("change", "write") and "nothing was found" in str(s["answer"])]
        if lost:
            lines.append("Not done, because the place was not found: " + "; ".join(lost[:4]))
        weak = [f"step {s['n']} ({board._short(s['title'], 80)})" + (": no file was changed" if "NOTHING WAS CHANGED in this step" in str(s["answer"]) else
                                                                      ": the model was stuck" if board.ended(s) == "stuck" else "")
                for s in self.steps() if s["sure"] == "unverified" and not str(s["title"]).startswith("Fix what still fails")]   # the last test run says it
        if weak:
            lines.append("Not verified: " + "; ".join(weak))
        return "\n".join(lines) if len(lines) > 3 else ""
