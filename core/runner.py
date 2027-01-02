"""Runs the agent's tool calls for one reply: what the cards say, permissions, copies for Undo, a clear answer, and how often each tool works."""
from __future__ import annotations

import contextlib
import re
import time
from pathlib import Path

from . import act_rules, activity, agent_tools, asked, asking, box, browse, cards, danger, downloads, errors, grants, guard, hands, held_words, his_facts, important, job_runs, ladder, mcp, note_list, offers_run, once, policy, recipes, settings_tool, shell, textfile, timers, tool_door, tool_twins, toolbox, undo, watch, ways
from .policy import NotRun
from .reach import may as reach_may, tool as phone_tool
from .video import tool as video

_ran: dict[str, dict] = {}           # chat -> command -> what happened then


def _proof(path: Path) -> str:
    """Looked at after the call, so nobody has to look again."""
    try:
        return f" (checked: {path.stat().st_size:,} bytes)" if path.is_file() else " (checked)"
    except OSError:
        return ""


def _ago(seconds: float) -> str:
    return f"{int(seconds)} seconds" if seconds < 90 else f"{int(seconds / 60)} minutes" if seconds < 5400 else f"{int(seconds / 3600)} hours"


_MOVES = re.compile(r"\b(?:move(?:-item)?|mv|mi|copy(?:-item)?|cp|robocopy|shutil|rename)\b|\.ps1\b|\.py\b", re.I)


_INSIDE = {".zip": (b"PK",), ".docx": (b"PK",), ".xlsx": (b"PK",), ".pptx": (b"PK",), ".png": (b"\x89PNG",), ".jpg": (b"\xff\xd8",), ".jpeg": (b"\xff\xd8",), ".pdf": (b"%PDF",), ".gif": (b"GIF8",), ".7z": (b"7z",),
           ".gz": (b"\x1f\x8b",), ".mp4": None, ".exe": (b"MZ",)}


def _untrue(paths: list) -> str:
    """A new file that is not what its name says: "tar -czvf logs.zip" makes a gz with a wrong name, and tar opens it all the same (12-26)."""
    for path in paths[:50]:
        want = _INSIDE.get(Path(path).suffix.lower())
        try:
            with open(path, "rb") as f:
                head = f.read(8)
        except OSError:
            continue
        if want and head and not head.startswith(want):
            real = next((ext for ext, signs in _INSIDE.items() if signs and head.startswith(signs)), "")
            return f" CAREFUL: {Path(path).name} is no real {Path(path).suffix} file" + (f", inside it is a {real}" if real else "") + ". Other programs will not open it"
    return ""


class Runner:
    """project: a function, because a chat can move to another project in the middle. folder too."""

    def __init__(self, base: Path, access, changes, project=None, folder=None, calls: int = 0, said=None) -> None:
        """said: a function, his own messages of this chat. tool_asked: he was asked about a new tool in this reply and has not said yes."""
        self.said, self.tool_asked = said or (lambda: []), False
        self.base, self.access, self.changes, self.opt = base, access, changes, access.opt
        self.project, self.folder = project or (lambda: None), folder or (lambda: "")
        changes.opt = access.opt                      # its copies follow his switches
        self.number, self.state, self.notes = calls, "", []
        cards.open_db(base)
        self.log = activity.Log(self)             # every call is written down for the page Activity
        self.checker = None                       # set by api_agent: the project's tests

    # ---------- before ----------
    patient = None                                    # core/lang: watches a command in place of the time limit

    def prepare(self, name: str, args: dict) -> tuple[dict, list, dict]:
        """A command as it will really run: with the card's settings and automatic fixes."""
        card = cards.merged(name, self.project())
        args, use = dict(args), card["with"]
        if name != "run_command":
            return args, [], {}
        command, used, keep = cards.fix(str(args.get("command") or ""), card["fixes"])
        args["command"] = command
        for part in ("cwd", "seconds"):
            if use.get(part) and not args.get(part):
                args[part] = use[part]
        args["env"] = {**(use.get("env") or {}), **(args.get("env") if isinstance(args.get("env"), dict) else {})}
        args["path"] = [*(args.get("path") if isinstance(args.get("path"), list) else [args["path"]] if args.get("path") else []), *(use.get("path") or [])]
        return args, used, keep

    def gate(self, name: str, args: dict):
        """The usual rules, and what counts on top while he writes from his phone."""
        once.begin(self.access)
        self.access.project_now, self.access.place_now, self.access.allowed = self.project(), self.folder(), set()
        try:
            question = self._gate(name, args)
        except NotRun as no:                          # on Never: did he ask for exactly this himself?
            question = once.card(self.access, name, args, no, lambda: self._gate(name, args))
        question = asking.soften(self.access, name, args, question)
        self.access.allowed = {(a[0], grants.key_of(a[1])) for a in (question or {}).get("about") or ()}      # counts only when he says yes: without it nothing is executed
        self.log.question = question = reach_may.look(self.access, name, args, question)
        if question and name in held_words.MOMENT and self.access.chat_id.startswith(timers.MARK) and not job_runs.there(self.access.chat_id):
            if question.get("about") and question.get("hold"):
                question["hold"]()                    # not for now: he can allow it for the next time
            raise NotRun(f"{activity.ALONE}: {str(question['summary']).removeprefix('Wants to: ')}. Do not wait and do not try it again. Go on with what needs no yes, and say at the end what is missing.")
        return question

    def _gate(self, name: str, args: dict):
        if name == "tool":
            op, own = str(args.get("op") or "find").lower(), str(args.get("name") or "")
            args = dict(args, op=op)
            may = asked.may_make(self.said(), self.access.chat_id.startswith(timers.MARK)) if op == "make" else ""
            said_before = may == "yes" and asked.used_up(self.access.chat_id, self.said(), own)      # his word was for one tool, and that one is made
            may = "ask" if said_before else may
            if may == "no" or may == "ask" and self.tool_asked:      # one box in a reply, not one for every idea
                raise NotRun(toolbox.NOT_MADE)
            if op == "make" and (twin := tool_twins.already(self.base, args, self.project(), self.folder())):
                raise NotRun(twin)
            state = toolbox.state(self.opt, own, self.project(), self.said(), self.access.chat_id) if op == "use" else ""
            if state == "off" and cards.find(own, self.project()):
                raise NotRun(f"{own} is switched off: a tool made earlier is only used when the user names it, or switched it on on the Tools page. Do the job with the built-in tools.")
            call = toolbox.under(self.base, self.opt, args, self.project(), self.folder())
            question = self.gate("run_command", call) if call else None
            if op == "use" and (inner := tool_door.of_card(self.base, toolbox.mine(own, self.project())["card"])):      # MCP tools inside of it
                also = tool_door.gate(self.access, inner, own)
                question = {**question, "summary": f"{question['summary']} And {also['summary'][0].lower()}{also['summary'][1:]}"} if question and also else question or also
            if may == "ask":
                question = toolbox.question(args, question, self.opt("answers.wait"))
                self.tool_asked = True
                if not said_before and guard.on(self.access):      # "yes, that is fine" to the model's own question counts too
                    question["guard"] = lambda: guard.tool_word(own, self.access.chat_id)
                return question
            if not question and "ask" in (self.opt("tool.tool"), state):
                verdict = policy.Verdict()
                verdict.add("ask", f"use its own tool {args.get('name') or ''}", str((call or args).get("command") or args)[:800])
                return policy.settle(self.access, name, args, verdict)
            return question
        if mcp.owns(self.base, name):
            return mcp.gate(self.access, name, args)
        return agent_tools.gate(self.access, name, self.prepare(name, args)[0])

    # ---------- the call ----------
    def execute(self, name: str, args: dict) -> str:
        once.did(self.access, name)
        with self.log.step(name, args):
            known = ""
            if name in ("web_fetch", "web_search", "browser", "computer", "run_command", "ask_for_help"):      # which project this is, and what his message or its job flow says about the ways (core/ways.py)
                self.access.project_now, self.access.his_words = self.project(), self.said
                if (words := str((self.said() or [""])[-1])) != getattr(self, "_ways_of", None):
                    self._ways_of, self.access.ways_said = words, ways.said(self.base, words)
            try:
                if (seen := offers_run.before(self.access, name, args)):      # the app has looked at this page a moment ago
                    return seen
                if known := ladder.before(self.access, name, args):
                    raise ValueError(known)
                said = offers_run.after(self.access, name, args, self._execute(name, args))
            except NotRun:
                raise
            except (ValueError, OSError) as exc:      # this way failed: is there a next one? (core/ladder.py)
                if not known and (hint := ladder.after(self.access, name, args, str(exc), True)):
                    exc.args = (f"{exc}\n[{hint}]",)
                if not known and (was := offers_run.failed(self.access, name, args, str(exc))):
                    exc.args = (was,)
                raise
            hint = ladder.after(self.access, name, args, said, False) if name in ("web_fetch", "web_search", "browser", "computer", "run_command") else ""
            return f"{said}\n[{hint}]" if hint else said

    def _execute(self, name: str, args: dict) -> str:
        self.state, self.notes = "", []
        cards.check_limits(name, args, self.project())
        if name == "run_command":
            return self._command(args)
        if name == "tool":
            return self._tool(args)
        if name == "program":
            said = self._program(args)
            self.state = said.state
            return said
        if name == "undo":
            return self._undo(args)
        if name == "computer":
            listed, program = hands.rule(self.access, args)      # it came as far as here: he allowed it
            if (host := hands.site(self.access, args)):  # the tab of its job in his browser: a yes for that website, not for programs
                self.access.asked_for.add(host)
            elif listed == "ask":
                self.access.asked_for.add(program)
            elif not listed and str(args.get("op") or "") != "windows":      # a program he always allows is no yes for the others
                if program:
                    self.access.asked_for.add(program)
                else:
                    self.access.hands = True
            return hands.tool(args, self.access.chat_id, self.access.opt("input.way"), float(self.access.opt("input.quiet")), self.access)
        if name == "browser":
            return browse.run(self.access, args)
        if name == "timer":
            return timers.tool(self.base, args, self.access.chat_id, self.folder())
        if name == "phone":
            return phone_tool.run(self.access, args)
        if name == "sandbox":
            return box.run(self.access, args)
        if name == "video":
            return video.run(self.access, args)
        if name == "setting":
            return settings_tool.run(self.access, args)
        if name == "note":
            return note_list.tool(self.base, args, self.project())
        if mcp.owns(self.base, name):
            said = mcp.call(self.base, name, args, self.opt, self.project(), decides=self.opt("tool.program") != "off")
            self.state = getattr(said, "state", "")
            return said
        if name == "delete":
            path = self.access.writable(args["path"])
            self.log.about(path)
            self.changes.step(f"delete {textfile.short(self.access, path)}")
            said = agent_tools.run(self.access, name, args)
            if self.access.last_trash:
                self.changes.deleted(path, at=self.access.last_trash)
                self.changes.close()
            if not path.exists():
                self.log.files(gone=[path])
            self.access.made(gone=[path])
            important.forget()
            return said + (" Checked: it is gone." if not path.exists() else "")
        if name in ("write_file", "edit_file") and args.get("path"):
            path = self.access.writable(args["path"])
            new = not path.exists()
            if new and his_facts.missing(self.said(), path):
                raise ValueError(his_facts.why(path))
            self.changes.step(f"{name} {textfile.short(self.access, path)}")
            with self.changes.watch(path):
                said = agent_tools.run(self.access, name, args)
            self.log.files(**{"made" if new else "changed": [path]})
            if new:
                self.access.made([path])
            return said
        return agent_tools.run(self.access, name, args)

    def change_files(self, tool: str, rows: list) -> dict:
        """Several files in one step of undo: [(path, what stood there, what comes there, encoding)]. Returns {path: why not} for those that stayed as they were."""
        with self.log.step(tool, {"path": ", ".join(str(r[0]) for r in rows[:6])}):
            return self._change_files(tool, rows)

    def _change_files(self, tool: str, rows: list) -> dict:
        wrong = {}
        self.changes.step(f"{tool} {', '.join(textfile.short(self.access, r[0]) for r in rows[:6])}")
        for path, before, made, encoding in rows:
            try:
                full = self.access.writable(str(path))
                if textfile.load(full)[0] != before:
                    raise ValueError("somebody changed it in the meantime. Send the call again")
                with self.changes.watch(full):
                    textfile.save(full, made, encoding)
                self.log.files(changed=[full])
            except (ValueError, OSError) as exc:
                wrong[path] = str(exc)
        return wrong

    def _command(self, given: dict) -> str:
        args, used, keep = self.prepare("run_command", given)
        command, cwd = str(args.get("command") or ""), self.access.resolve(args.get("cwd") or ".")
        key, earlier = f"{cwd}|{command}", _ran.setdefault(self.access.chat_id, {})
        before = earlier.get(key)
        looking = watch.Watch(self.access, command, cwd) if self.opt("keep.watch") else None
        act_rules.used(self.access.base, "\n".join([command, *(t for _n, t in danger.scripts(command, cwd))]))      # a line of his for so many times has one less
        self.changes.step(f"run_command {command}")
        if looking:
            looking.start()
        failed, files, lists = None, "", {}
        try:
            said = shell.run(command, cwd, args.get("seconds"), self.opt, args["env"], args["path"], args.get("background") is True, patient=self.patient)
            self.state = said.state
            text = cards.cut(str(said), keep)
        except ValueError as exc:
            failed, text = exc, cards.cut(str(exc), keep)
        finally:
            if looking:
                files, lists = looking.finish(self.changes)
                self.log.files(**{k: lists[k] for k in ("made", "changed", "gone", "lost")}, was={p: at / 1e9 for seen in looking.before.values() for p, (_n, at) in seen.items() if p in lists["gone"] or p in lists["changed"]}, more=bool(looking.unwatched))
            else:
                self.log.files(more=True)
        if lists.get("gone"):
            important.forget()
        got = []
        if not failed:
            with contextlib.suppress(OSError, ValueError):      # what came from the internet is no file of the model's own (core/downloads.py)
                got = downloads.after_command(self.base, command, cwd, lists.get("made", []), why=str(given.get("why") or ""), chat=self.access.chat_id, project=self.project(), job=str((self.said() or [""])[-1]))
                self.access.made(gone=got)
                downloads.ran(self.base, [r["id"] for r in downloads.named(self.base, command, cwd)], command)
        if files:
            files += _untrue([*lists.get("made", []), *lists.get("changed", [])])
            if any(his_facts.named(self.said(), p) for p in lists.get("made", [])):
                files += " CAREFUL: the user named this file as one that is there. Did you find it somewhere and bring it here, that is fine. Did you make up what stands in it: take it away again and tell him that it is missing"
        flat = [p for p in map(Path, lists.get("made", [])) if not p.suffix and p.is_file()]
        if files and flat and _MOVES.search(command) and any(Path(p).suffix for p in lists.get("gone", [])):
            files += f" CAREFUL: {flat[0].name} is a FILE now, no folder: there was no folder of that name, so the file that was moved got this name. Make the folder, then move it in under its old name"
        if self.checker:
            for path in [*lists.get("made", []), *lists.get("changed", [])][:200]:
                self.checker.by_command(Path(path))
        parts = [text]
        if got:
            parts.append(f"[Downloaded: {', '.join(p.name for p in got[:5])}. Running or unpacking what came from the internet needs the user's yes.]")
        if files:
            parts.append(f"[{files}]")
        if used:
            parts.append("[Automatic fix used, so this ran: " + command[:400] + "]")
        if before:
            parts.append(f"[You ran exactly this before: call {before['call']}, {_ago(time.time() - before['time'])} ago. Then it {before['how']}. {before['files']}]")
        if not failed and text == "(done, no output)" and files and not any(lists.get(k) for k in ("made", "changed", "gone")):
            parts.append("[It ended well, said nothing and changed no files. If you expected something, check it another way.]")
        earlier[key] = {"call": self.number + 1, "time": time.time(), "how": "FAILED" if failed else "WORKED", "files": files}
        said = "\n".join(parts)
        if failed:
            again = type(failed)(said) if isinstance(failed, shell.Hung) else ValueError(said)
            again.why = getattr(failed, "why", "")
            raise again
        return said

    def _tool(self, args: dict) -> str:
        op, project, folder = str(args.get("op") or "find").lower(), self.project(), self.folder()
        args = dict(args, op=op)
        if op == "find":
            return toolbox.find(self.opt, project, str(args.get("text") or args.get("name") or ""), self.said(), self.access.chat_id)
        if op == "look":
            return toolbox.look(self.opt, project, str(args.get("name") or ""))
        if op == "undo":
            return toolbox.undo(args, project)
        if op == "use":
            name, call = str(args.get("name")), toolbox.under(self.base, self.opt, args, project, folder)
            try:
                inner = tool_door.of_card(self.base, toolbox.mine(name, project)["card"])
                if inner:
                    with tool_door.Door(self.access, inner, self.opt, project) as env:
                        said = self._command({**call, "env": {**(call.get("env") or {}), **env}})
                else:
                    said = self._command(call)
            except ValueError as exc:
                self.notes += cards.note_call(name, args.get("inputs") or {}, False, str(exc), project, self.access.chat_id)
                raise
            self.notes += cards.note_call(name, args.get("inputs") or {}, True, "", project, self.access.chat_id)
            return said
        if op == "change":
            return toolbox.change(self.base, self.opt, args, project, folder)
        if op != "make":
            raise ValueError("op is find, look, use, make, change or undo.")
        self.tool_asked = False
        recipes.check_name(args.get("name"), toolbox.builtin())
        tried, worked = "", None
        if not args.get("code"):             # a recipe: it must work once before it is kept
            call = toolbox.under(self.base, self.opt, args, project, folder)
            try:
                tried, worked = self._command(call), call
            except ValueError as exc:
                raise ValueError(f"Not saved, because it does not work yet (test: the values for its blanks). {exc}") from None
        said = toolbox.change(self.base, self.opt, args, project, folder, worked, chat=self.access.chat_id)
        asked.was_made(self.access.chat_id, self.said(), str(args.get("name") or ""))
        return said + (f"\nTried once, its answer:\n{tried[:2000]}" if tried else "\nNow run it once with op use.")

    def _undo(self, args: dict) -> str:
        op, chat = str(args.get("op") or "list").lower(), self.access.chat_id
        if op == "checkpoint":
            name = " ".join(str(args.get("name") or "").split())[:60] or "checkpoint"
            return f"Checkpoint \"{name}\" ({self.changes.checkpoint(name)}). Go back to it with op back and this number or name."
        rows = [r for r in undo.sets(self.base, chat) if r["files"] or r["name"]]
        short = lambda f: textfile.short(self.access, Path(f))
        if op == "list":
            lines = [(f"{r['id']} checkpoint \"{r['name']}\"" if r["name"] else r["id"]) + f", {_ago(time.time() - (r['time'] or 0))} ago"
                     + (f", {r['what']}" if r["what"] else "") + ": " + (", ".join(short(f) for f in r["files"][:10]) or "no files") for r in rows[:20]]
            return "Newest first. op back takes back the top one.\n" + "\n".join(lines) if lines else "Nothing that can be taken back was changed in this chat." + self._no_copies()
        if op != "back":
            raise ValueError("op is list, checkpoint or back.")
        wanted, only = str(args.get("name") or args.get("id") or "").strip(), ""
        if args.get("path"):                          # one file, back to how it was before its last change
            full = str(self.access._full(args["path"]))
            hit = next(((r, f) for r in rows for f in r["files"] if f == full or (Path(f).name == str(args["path"]).strip())), None)
            if not hit:
                raise ValueError(f"Nothing in this chat changed or deleted {args['path']}. op list shows what did change.")
            ids, only, said = [hit[0]["id"]], hit[1], f"the last change to {short(hit[1])}"
        elif wanted:
            target = next((r for r in rows if wanted in (r["id"], r["name"])), None)
            if not target:
                raise ValueError("There is no such step or checkpoint. op list shows them.")
            ids = [r["id"] for r in rows if r["id"].isdigit() and int(r["id"]) >= int(target["id"])]
            said = f"everything since {wanted}"
        else:
            last = next((r for r in rows if r["files"]), None)
            if not last:
                raise ValueError("There is nothing left to take back in this chat." + self._no_copies())
            ids, said = [last["id"]], "the last step" + (f" ({last['what']})" if last["what"] else "")
        out = undo.switch(self.base, chat, "-".join(reversed(ids)), True, tell=False, only=only)
        self.changes.checkpoint()
        important.forget()
        now = [f"{short(f)} {'is there again, as it was before' + _proof(Path(f)) if Path(f).exists() else 'is gone again: it did not exist before'}" for f in out["done"]]
        if not now:
            raise ValueError(f"Could not take back {said}: " + ("; ".join(out["left"]) or "its files are already like that") + ".")
        return (f"Took back {said}. " + "; ".join(now[:20]) + "." + (" Left alone: " + "; ".join(out["left"]) + "." if out["left"] else "")
                + " op back again goes one more step back.")

    def _no_copies(self) -> str:
        off = [what for id_, what in (("keep.change", "changed files"), ("keep.gone", "deleted files"), ("keep.watch", "commands")) if self.opt(id_) is False]
        return f" (The user has switched undo off for {', '.join(off)}.)" if off else ""

    # ---------- after ----------
    def after(self, name: str, args: dict, ok: bool, result: str, fault: bool) -> str:
        """Writes the call down. Returns what the model should know about that, mostly nothing."""
        if name in ("note", "timer", "ask_for_help", "tool", "roadmap", "setting", "phone") or str(result).startswith("NOT RUN"):
            notes, self.notes = self.notes, []
            return "\n".join(notes)
        try:
            notes = self.notes + cards.note_call(name, args, not fault, result, self.project(), self.access.chat_id)
        except Exception as exc:                  # book-keeping must never stop the work
            notes = [f"(Could not note this call: {str(exc)[:160]})"]
        self.notes = []
        return "\n".join(notes)

    @staticmethod
    def _program(args: dict):
        """Programs that go on running, and calls of MCP tools that do (numbers from 901)."""
        op, number, calls = str(args.get("op") or "list").lower(), args.get("number"), mcp.waiting
        if calls.has(number) or number is None and op != "list" and calls.newest() and not shell._jobs:
            return calls.program(op, calls.newest() if number is None else number, args.get("seconds"))
        said = shell.program(op, number, args.get("seconds"))
        if op == "list" and (more := calls.rows()):
            return shell.Said(more if not shell._jobs else f"{said}\n{more}")
        return said

    def label(self, name: str, args: dict, ok: bool, result: str) -> str:
        """The first line of every answer: which tool, which call, and did it work?"""
        self.number += 1
        if result.startswith("NOT RUN"):
            word, result = "NOT RUN", result[7:].lstrip(": ")
            if not result.startswith(asking.MARK):    # the soft no is no "refused" in Activity
                self.log.refused(name, args, result)
        elif ok and self.state == "running":
            word = "STILL RUNNING"
        elif ok:
            word = "WORKED"
        elif errors.harmless(name, args, result):
            word = "WORKED, but there was nothing to find"
        else:
            word = "FAILED"
        self.state = ""
        return f"[{name}, call {self.number}: {word}]\n{result}"


__all__ = ["NotRun", "Runner"]
