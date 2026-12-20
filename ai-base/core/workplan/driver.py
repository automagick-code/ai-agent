"""The driver (setting plan.driver): the app walks a ready-made flow and runs the fixed commands itself; the model does only the step
in front of it, with only the tools for that step, and closes it with one tool, done. See claude/DESIGN-DRIVER.md.

Mixed into Plan (manager.py). Every method here is used only when self.driver is on."""
from __future__ import annotations

import json
import re
from pathlib import Path

from agent_memory import db

from .. import projcmds, projects, tasktree
from ..policy import NotRun
from . import board, flows, jobs, kinds, moves, planner, rails, store

_TEXT = {"type": "string"}
DONE = {"type": "function", "function": {"name": "done", "description":
        "Finish YOUR TASK NOW. answer: the result of this step, complete (exact names, paths, lines). items: for find and understand steps, "
        "one entry per problem or place: file, line, what. The app checks them against the files and keeps them.",
        "parameters": {"type": "object", "required": ["answer"], "properties": {
            "answer": _TEXT, "items": {"type": "array", "items": {"type": "object", "required": ["file", "what"], "properties": {
                "file": _TEXT, "line": {"type": "integer"}, "what": _TEXT}}}}}}}
STUCK = {"type": "function", "function": {"name": "stuck", "description":
         "YOUR TASK NOW cannot be done as planned. why: what is in the way, and what you would need. The app then changes the plan or asks the user.",
         "parameters": {"type": "object", "required": ["why"], "properties": {"why": _TEXT}}}}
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
3. Finish the task with done (the note says which fields). If it cannot be done as planned: stuck, with why.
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
    "write": "AFTER DONE: the app checks that the file is there and moves on; the tests run in a later step.",
    "check": "AFTER DONE: the app moves on, or adds a step to fix what failed.",
    "ask": "AFTER DONE: the app shows your answer to the user and waits for them.",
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


_NOT_STUCK = re.compile(r"\bnot (?:really )?stuck\b|\benough to (?:proceed|go on|continue|start|build)\b|\bI have enough\b|"
                        r"\bcan (?:proceed|go on|continue)\b|\bready to (?:proceed|implement|build)\b", re.I)
_SCRATCH = re.compile(r"(^_)|check|verify|scratch|tmp|temp|debug|cleanup|probe|try_?it", re.I)
_SCRIPT = {".ps1", ".bat", ".cmd", ".sh", ".vbs"}


def off_path(kind: str, path: str, root: str) -> str:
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
    if p.suffix.lower() in _SCRIPT:
        return f"{p.name} is a script, and nothing can be run in this step. The app runs the tests itself after done."
    if _SCRATCH.search(p.stem) and "tests" not in [x.lower() for x in p.parts[:-1]]:
        return f"{p.name} looks like a scratch file (a check or a try-out). Do not make extra files: the app checks the work itself after done."
    return ""


def _check_made(plan, step: dict) -> tuple[bool, str]:
    """The files this job wrote: are they there, and does Python compile (nothing is run)."""
    paths = list(dict.fromkeys(str(c["what"]).strip() for c in store.job_calls(plan.lt.goal_id)
                               if c["ok"] and c["tool"] in ("write_file", "edit_file")))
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
    return ok, "\n".join(lines)


APP_CHECKS = {"made": _check_made}


def driver_system(text: str) -> str:
    for pattern, new in ROLE_SWAP:
        text = pattern.sub(new, text)
    return text.rstrip() if text.endswith("\n") else text


TASK = {
    "find": "Use look with the words and names you are after (one call can take several); it shows the places with line numbers. Then call done.",
    "understand": "Use look (or read_file) for the code it rests on until you can say how it works or why it goes wrong; then call done.",
    "decide": "No looking needed unless something is missing: decide from what is known, then call done.",
    "change": "Make the changes with edit_file (use the exact current text shown in WHAT IS KNOWN or read the file first). When all changes "
              "for this step are made, call done. The app runs the tests after you.",
    "write": "Write the file(s) with write_file or edit_file, then call done.",
    "web": "Search, then open the best pages. Facts come from those pages. Then call done.",
    "check": "Run it, then call done with what it showed.",
    "ask": "Ask the user in one or two sentences, then stop.",
}


class Driver:
    # ---------- state of the flow ----------
    def _dstate(self) -> dict:
        try:
            return json.loads(db.get_setting(f"driver:{self.lt.goal_id}") or "{}") or {}
        except (ValueError, TypeError):
            return {}

    def _dsave(self, st: dict) -> None:
        db.set_setting(f"driver:{self.lt.goal_id}", json.dumps(st))

    def _flow_plan(self, message: str) -> bool:
        """A known job type: its steps go in, and the model is not asked to plan. False = not a known type."""
        flow = jobs.classify(message)
        if not flow and self.ask and (planner.needed(message) or jobs.about_files(message)):   # no keyword fits: the model picks
            flow = jobs.pick(self.ask, message)
            if flow:
                self.extra += f"The app sorted this request as a {flow} job (the model picked it from the job list).\n"
        if not flow:
            return False
        st = {"flow": flow, "app": {}, "rules": {}, "rounds": 0, "found": []}
        root = self._proot()
        made = {jobs.target(a).replace("\\", "/").lower() for _, a in (jobs.recipe(message) or [(flow, message)])} - {""}
        gone = [g for g in flows.missing_named(message, root) if g.replace("\\", "/").lower() not in made]   # the file the job makes is not missing
        if gone:
            st["missing"] = gone
        if gone and flow in ("fix", "answer", "investigate", "transform"):   # what the job is about is not there: say so
            near = sorted({p.name for name in gone for p in [Path(root) / name.replace("\\", "/")] if p.parent.is_dir()
                           for p in p.parent.iterdir() if p.is_file()})[:20]
            store.add(self.lt.goal_id, "ask", f"Tell the user that {', '.join(gone)} is not in {root} (checked by the app)"
                      + (f"; files there: {', '.join(near)}" if near else "") + ". Ask how to go on. Do not look further.")
            self._dsave(st)
            tasktree.advance(self.lt.goal_id)
            return True
        parts = jobs.recipe(message) or [(flow, message)]
        if len(parts) > 1:                            # several jobs in a row: each keeps its own flowchart; the note says which one is on
            st["flow"], st["parts"], st["of"] = parts[0][0], [{"job": j, "ask": a} for j, a in parts], {}
        for i, (job, ask) in enumerate(parts):
            skip = bool(i) and parts[i - 1][0] == "investigate" and job in ("fix", "change")   # the cause is known: no second search
            for kind, title, app, rules in jobs.steps(job, ask):
                if skip and kind == "find":
                    skip = False
                    continue
                task_id = store.add(self.lt.goal_id, kind, title)
                if app:
                    st["app"][str(task_id)] = app
                if rules:
                    st["rules"][str(task_id)] = rules
                if len(parts) > 1:
                    st["of"][str(task_id)] = i
        self._dsave(st)
        tasktree.advance(self.lt.goal_id)
        return True

    def _proot(self) -> str:
        folder = projects.folder(self.lt)
        if folder:
            return folder
        for hit in re.findall(r"(?:[A-Za-z]:\\|/)[^\s\"',]+", self.message or ""):
            hit = hit.rstrip(".,")
            if Path(hit).is_dir():
                return hit
        return ""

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
        if not now:
            return [DONE]
        if now["kind"] in ("find", "understand") and self._looks(now) >= flows.LOOK_MAX:
            return [s for s in self._all if s["function"]["name"] in ("done", "stuck")]
        wanted = set(flows.TOOLS.get(now["kind"], ())) | KEEP_TOOLS | {"done", "stuck"}
        if now["kind"] == "check" or (now["kind"] == "change" and self._dstate().get("flow") == "operate"):
            wanted |= {"project_command"}
        if now["kind"] in ("find", "understand") and self._dstate().get("flow") == "analyze":
            wanted |= {"table"}
        return [s for s in self._all if s["function"]["name"] in wanted]

    def _looks(self, now: dict) -> int:
        return sum(1 for c in store.calls(now["id"]) if c["tool"] not in ("done", "stuck"))

    # ---------- the app does its steps ----------
    def _drive(self) -> None:
        """While the step in front is one the app runs itself, run it, judge it, go on."""
        if not self.mine:
            return
        for _ in range(12):
            now, st = self.now(), self._dstate()
            name = st.get("app", {}).get(str(now["id"])) if now else None
            if not name:
                return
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
            if not entry:                             # the app has no such command here: the model does the step
                st["app"].pop(str(now["id"]), None)
                self._dsave(st)
                self.extra += (f"The app knows no '{name}' command for this project, so this step is yours. Find how it is done "
                               "(README, files), do it, then call done.\n")
                return
            ok, out = self._pc(name, entry, now)
            self._judge(now, name, ok, out)

    def _pc(self, name: str, entry: dict, step: dict) -> tuple[bool, str]:
        """Runs a project command and puts it in the history like any tool call, so numbers, transcript and prompt stay right."""
        if entry.get("check"):
            ok, out = entry["check"](self, step)
            shown = f"the app checks the files ({name})"
        else:
            more = projcmds.extra_args(name, self.message)
            ok, out = projcmds.run(entry, more)
            shown = projcmds.shown(entry, more)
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
        if name not in ("tests", "made"):
            self.close(step, note, "", "high" if ok else "unverified", by_app=True)
            return
        result = jobs.outcome(ok, self._changed_any() or name == "made")
        action = jobs.rule(st.get("rules", {}).get(str(step["id"]), {}), result)
        getattr(self, f"_act_{action}", self._act_next)(step, name, note, st)

    # ---------- what a flowchart can do on an outcome ----------
    def _act_next(self, step: dict, name: str, note: str, st: dict) -> None:
        self.close(step, note, "", "high", by_app=True)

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
            store.add(self.lt.goal_id, "write", "Write a test that shows the problem: it must fail on the code as it is now", after=find)
        tasktree.advance(self.lt.goal_id)

    def _act_nothing_to_fix(self, step: dict, name: str, note: str, st: dict) -> None:
        self.close(step, note + "\nAll tests pass already: nothing to fix.", "", "high", by_app=True)
        for s in self.steps():
            if not s["done"] and not st.get("app", {}).get(str(s["id"])) == "reset":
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
        return f"ran {projcmds.shown(known[name], args)}: {'worked' if ok else 'FAILED'}\n{out}"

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

    # ---------- the model closes a step ----------
    def _done(self, args: dict) -> str:
        now = self.now()
        if not now:
            return "All steps are done. Write the answer to the user now."
        answer = str(args.get("answer") or "").strip()
        if now["kind"] == "ask":                      # 12-20 rename r1: the model "answered" its own question with done and went on
            raise NotRun("This step asks the USER. Write the question to the user in plain words now and stop (no tool). "
                         "The user's answer opens the next step.")
        items = args.get("items") if isinstance(args.get("items"), list) else []
        bad, good = [], []
        for it in items:
            if not isinstance(it, dict):
                continue
            path, line, what = str(it.get("file") or ""), it.get("line"), str(it.get("what") or "")
            full = self._full_path(path)
            if not full and self._full_path(path, folder=True):     # a folder is a fine place to name; any line number is dropped
                good.append({"file": self._full_path(path, folder=True), "line": 0, "what": what, "step": now["n"]})
                continue                              # a folder is a fine place to name (no line)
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
            good.append({"file": full, "line": line if isinstance(line, int) else 0, "what": what, "step": now["n"]})
        if bad and store.refuse(now["id"]) <= int(self.opt("plan.no")):
            raise NotRun("Not kept yet: " + "; ".join(bad) + ". Check the file names and line numbers (read the file), then call done again.")
        acted = any(c["tool"] == "project_command" and c["ok"] and c["changed"] for c in store.calls(now["id"]))
        if (now["kind"] in ("change", "write") and not acted and not kinds.enough(now["kind"], store.calls(now["id"]))
                and not self._done_earlier(now, answer, good) and store.refuse(now["id"]) <= int(self.opt("plan.no"))):
            raise NotRun("No file was changed in this step yet. Make the change with edit_file / write_file first, then call done.")
        if len(answer) < 3 and not good:
            raise NotRun("answer is empty: write what you found or did in this step.")
        st = self._dstate()
        st.setdefault("found", []).extend(good)
        self._dsave(st)
        text = answer + ("\n" + "\n".join(f"- {g['file']}" + (f" line {g['line']}" if g["line"] else "") + f": {g['what']}" for g in good) if good else "")
        said = self.close(now, text, "", "high")
        for n in list(self.pending):
            self.pending.pop(n, None)
        if not good and jobs.rule(st.get("rules", {}).get(str(now["id"]), {}), "empty") != "next":
            self._act_not_found(now, "", "", st)
            nxt = self.now()
            said += ("\nNothing was found, so the app drops the steps that would build on it. " +
                     (f"NOW: {board.step_line(nxt)}" if nxt else "All steps are done. Write the answer to the user now: say what was not found and where you looked."))
        return said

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
        if _NOT_STUCK.search(why):                    # 12-19 reserve r2: "Not stuck, I have enough": stuck as a way to keep looking
            raise NotRun("You say you are not stuck. Call done now with what you found (answer + items); the next step comes after that.")
        self.close(now, f"STUCK: {why}", "", "unverified")
        store.add(self.lt.goal_id, "ask", f"Ask the user how to go on: {why}", after=now)
        tasktree.advance(self.lt.goal_id)
        nxt = self.now()
        return f"Noted. The app asks the user. NOW: {board.step_line(nxt)}" if nxt else "Noted."

    def _full_path(self, path: str, folder: bool = False) -> str:
        if not path:
            return ""
        p = Path(path)
        for cand in ([p] if p.is_absolute() else []) + ([Path(self._proot()) / path] if self._proot() else []):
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
        rows, part_of, last = [], st.get("of", {}), None
        for s in steps:
            i = part_of.get(str(s["id"]))
            if st.get("parts") and i is not None and i != last:
                rows.append(f"-- job {i + 1} of {len(st['parts'])}: {st['parts'][i]['job']}: {board._short(st['parts'][i]['ask'], 160)}")
                last = i
            mark = ("drop" if s["sure"] == "dropped" else "done") if s["done"] else "HERE" if now and s["id"] == now["id"] else "    "
            rows.append(f"{s['n']}. [{mark}] {s['kind']}: {board._short(s['title'], 200)}" + (" (the app does this)" if app.get(str(s["id"])) else ""))
        parts.append("PLAN\n" + "\n".join(rows))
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
                     "TOOLS FOR THIS STEP: " + (", ".join(tools) or "none needed"),
                     "WHEN DONE: call done. " + flows.FIELDS.get(now["kind"], "answer: the result.") + " If it cannot be done as planned: call stuck with why.",
                     AFTER.get(now["kind"], "AFTER DONE: the app opens the next step.")]
            later = [s for s in steps if not s["done"] and s["id"] != now["id"]]
            if later:
                lines.append(f"NEXT STEP: {later[0]['n']}. {later[0]['kind']}: {board._short(later[0]['title'], 160)}"
                             + (" (the app does this)" if app.get(str(later[0]["id"])) else ""))
            if now["kind"] in ("find", "understand"):
                n = self._looks(now)
                lines.append(f"CALLS IN THIS STEP: {n} (a {now['kind']} step usually needs 2-{flows.LOOK_BUDGET})." + (
                    " That is enough looking: call done with what you found, or stuck if it is not there." if n >= flows.LOOK_BUDGET else ""))
            if st.get("missing"):
                lines.append("NOT THERE (checked by the app): " + ", ".join(st["missing"]) + ". Do not search for these again.")
            if calls:
                lines.append("DONE IN THIS STEP: " + "; ".join(f"call {c['number']} {c['tool']} {board._short(c['what'], 70)} {'ok' if c['ok'] else 'FAILED'}" for c in calls[-8:]))
            parts.append("\n".join(lines))
        else:
            parts.append("All steps are done. NEXT: write the answer to the user: what they asked to be told, in plain words, from the step results above. "
                         "Do not list commands, test output or changed files: the app adds those facts under your answer. No more tools.")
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
            self._told = True
            return "", self._facts()
        asks = (text.rstrip().endswith("?") or "?" in text[-200:])
        if now["kind"] == "ask" or asks:
            if now["kind"] == "ask":
                self.close(now, f"Asked the user: {board._short(text, 600)}", "", "high", by_app=True)
            db.set_setting(f"asked:{self.chat}", str(self.lt.goal_id))
            return "", ""
        self.nudged += 1
        if self.nudged > 2:
            return "", f"\n\nNot finished: step {now['n']}, {now['title'][:160]}. Say \"continue\" to go on."
        return (f"[check] From the app, not the user. Step {now['n']} is still open. YOUR TASK NOW: {now['title']}. "
                f"When it is done, call done ({flows.FIELDS.get(now['kind'], 'answer')}). If it cannot be done: call stuck with why."), ""

    # ---------- the end, facts ----------
    def _facts(self) -> str:
        """Written by the app from its records, under the model's answer: these cannot be wrong."""
        kept = store.kept(self.lt.goal_id)
        changed = list(dict.fromkeys(c["what"] for c in kept if c.get("found") == "edit" and c["ok"]))
        runs = [c for c in kept if c.get("found") == "run"]
        tests = [c for c in runs if c["tool"] == "project_command" and str(c["what"]).startswith("tests")] or [c for c in runs if rails.testlike(c["kept"])]
        reset = [c for c in runs if c["tool"] == "project_command" and str(c["what"]).startswith("reset")]
        lines = ["", "---", "Checked by the app:"]
        if changed:
            lines.append("Files changed: " + ", ".join(changed[:12]))
        if tests:
            last = tests[-1]
            got = [l for l in str(last["kept"]).splitlines()[1:] if re.search(r"\b(?:Ran \d+|OK|FAILED|passed|failed|error)", l)]
            lines.append(f"Last test run: {'passed' if last['ok'] else 'FAILED'}" + (f" ({'; '.join(got[-2:])})" if got else ""))
        if reset:
            lines.append(f"Reset: {'done' if reset[-1]['ok'] else 'FAILED'}: " + board._short(str(reset[-1]["kept"]).splitlines()[-1] if reset[-1]["kept"] else "", 200))
        weak = [str(s["n"]) for s in self.steps() if s["sure"] == "unverified"]
        if weak:
            lines.append("Not verified: step " + ", ".join(weak))
        return "\n".join(lines) if len(lines) > 3 else ""
