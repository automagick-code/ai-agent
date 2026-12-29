"""THE COMMAND DESK: the model says what it wants run, the app builds the command, runs it, and mends it when the COMMAND was wrong. When the program or its tests fail, that is the worker's work and nothing is touched.
desk_build.py builds, desk_sort.py says why it failed, desk_fix.py mends, learn.py keeps what helped, desk_say.py makes the answer short, desk_card.py gets to know programs nobody has used here yet. Every command, also a mended one, goes through the gate first."""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

from . import desk_build as build, learn_program
from . import desk_card, desk_projects, project_tools
from . import desk_fix as fix
from . import desk_say as say
from . import desk_sort as sort
from . import learn, run_forms, ways_desk
from .desk_sort import COMMAND, MISSING, NOT_ALLOWED, PROGRAM, UNSURE, sort_failure   # noqa: F401
from .errors import harmless
from .policy import NotRun
from .this_app import protect

TRIES, MOST = 3, 180
WHOLE = "\n\n[the whole output:]\n"
STOPS = re.compile(r"\b(?:taskkill|tskill|Stop-Process|spps|pkill|killall)\b|(?:^|[;&|]\s*)kill\s+-?\w", re.I)
SPEC = {"type": "function", "function": {"name": "run", "description": "Runs something of the project; the app finds out how it is started here and writes the command itself. what \"tests\": the project's tests (leave target out for all of them, or a test file, or the name of one test). "
        "what \"build\": builds or compiles a project of another language (C#, C++, Rust, Go, Java, TypeScript ...) and lists each mistake once, with its line of code. what \"program\": starts a program of the project (target: its file, leave it out for the main one; args: its arguments, one entry each, no quotes around them). what \"python file\": one Python file that is there already, the same way; a few lines of Python without a file: target \"-c\", args: [the code]. what \"command\": a command line of your own as target. "
        "The answer says WORKED or FAILED, the real command, and what matters of the output.",
        "parameters": {"type": "object", "required": ["what"], "properties": {"what": {"type": "string", "enum": list(build.KINDS)}, "target": {"type": "string"}, "args": {"type": "array", "items": {"type": "string"}},
                                                                              "typed": {"type": "array", "items": {"type": "string"}, "description": "For a program that asks: what is typed into it, one entry for each line."},
                                                                              "seconds": {"type": "integer", "description": "How long it may take. Say more for long work (an analysis, a big build), or let it run in the background and look at it later."}}}}}


ABSENT = re.compile(r"(?:INFO: Could not find files for the given pattern\(s\)\.|No (?:installed )?package found matching input criteria\.?)[^\n]*$", re.I)
SEARCHES = re.compile(r"\s*(?:where(?:\.exe)?\s|(?:Get-Command|gcm)\s|winget(?:\.exe)?\s+(?:list|search|show)\b)", re.I)

class Said(str):
    """The answer for the model. ok; command, cwd: what really ran last; kind: why it failed; whole: the whole output; corrected: what was wrong before, "" = nothing; held: a mended command that was not allowed to run, and why it was made; call, got: for Record.note(). card: what was added about the program itself."""
    ok, command, cwd, kind, whole, corrected, held, wanted, card = False, "", "", "", "", "", "", "", ""

    @property
    def call(self) -> dict:
        return {"name": "run_command", "arguments": json.dumps({"command": self.command or self.wanted, "cwd": self.cwd}, ensure_ascii=False)}

    @property
    def got(self) -> str:
        return str(self) if self.ok else f"error: {self}"

    @property
    def shortened(self) -> bool:
        return len(sort.clean(self.whole).strip()) > len(self) - len(self.card) + 300

    def for_note(self, text: str = "") -> str:
        """For Record.note(): without the first lines (label, WORKED or FAILED, the command). The record has the command already, and its rows are short."""
        said = re.sub(r"^(?:error: )?(?:\[[^\n]*\]\n)?(?:ERROR: )?(?:(?:WORKED|FAILED): [^\n]*\n?)?", "", text or str(self))
        return said if self.ok else f"error: {said}"

    def all(self, text: str = "") -> str:
        """For look_again: what the worker got (text), and under it the whole output if something of it was left out."""
        text, whole = text or self.got, sort.clean(self.whole).strip()
        return text if not whole or whole in text or whole == "(done, no output)" else f"{text}{WHOLE}{whole}"


class _Wide:
    """His settings, but the output comes whole (the desk shortens it itself), and a command the desk wrote for PowerShell runs there."""
    output = 400_000                                  # read by shell.run

    def __init__(self, real, own: bool) -> None:
        self._real, self._own = real, own

    def __call__(self, id_, *more):
        return "powershell" if id_ == "run.shell" and self._own else self._real(id_, *more)

    def __getattr__(self, name):
        return getattr(self._real, name)


class Desk:
    def __init__(self, root, execute, gate, *, yes, ask=None, runner=None, project=None, left=lambda: 1e9, log=lambda text: None, windows: bool = build.WINDOWS, strict: bool = False, learn: bool = True) -> None:
        """execute(name, args) -> text or ValueError; gate(name, args) -> None, a question, or NotRun. yes(question) -> bool: what happens with a question of the gate (a dict with "summary").
        ask(question, shape, system) -> dict; None = no model is asked. project: its number in the memory (or a function), None = fixes are only remembered while this desk lives. left(): the seconds the job still has.
        yes may also answer with a text: why it did not run. strict: he sits there and his switches count to the letter (the real chat): "Think twice" goes back to the model, a no to a mended command ends the mending, his time limits hold. learn: tool cards for programs it does not know; False for commands whose answer the worker never sees."""
        self.root, self.execute, self.gate, self.yes, self.ask, self.runner, self.left, self.log, self.windows = Path(root).resolve(), execute, gate, yes, ask, runner, left, log, windows
        self._project = project if project is not None else getattr(runner, "project", None)
        self.typed, self.gone = "", None              # gone: the kept form that was put in for this command and failed
        self.strict, self.more = strict, {}           # more: what the model gave besides the command (env, path, background, why)
        self.cards = desk_card.Cards(self) if learn else None
        self.ways = ways_desk.Ways(self)              # which form of a command is known to fail here, and which one works
        self.outputs, self.fixed = [], []             # every whole output; [(wrong command, folder, the mended one)] of this desk

    @property
    def project(self):
        return self._project() if callable(self._project) else self._project

    # ---------- for the worker's loop ----------
    def call(self, name: str, args: dict) -> Said:
        """A call of the model: run, or its own run_command, which is read, sorted and mended the same way."""
        if not isinstance(args, dict):
            return self._no("the arguments are no JSON object")
        self.more = {k: args[k] for k in (("env", "path", "background", "why") if name == "run_command" else ("why",)) if args.get(k)} if self.strict else {}
        lines = args.get("typed") if name != "run_command" and str(args.get("what") or "").strip().lower() in ("program", "python", "python file", "file", "script") else None      # never into a command line: a shell would run it, past the gate
        self.typed = base64.b64encode(("\n".join(map(str, lines if isinstance(lines, list) else [lines])) + "\n").encode()).decode() if lines else ""
        if name == "run_command":
            return self.run("command", args.get("command"), (), args.get("seconds"), args.get("cwd"))
        if code := build.typed_code(args, self.root):      # it gave the Python itself, in one of the wrong places
            self.typed = ""
            return self.run("python file", "-c", [code], args.get("seconds"))
        return self.run(args.get("what"), args.get("target"), args.get("args"), args.get("seconds"))

    def run(self, what: str = "command", target: str = "", args=(), seconds=None, cwd=None) -> Said:
        kind = str(what or "command").strip().lower()
        try:
            built = self._own_tests() if kind == "tests" and not str(target or "").strip() and not args else None      # the project starts them in a way of its own
            built = built or build.build(what, target, args, self.root, self.windows)
            if cwd:
                built.cwd = (self.root / Path(str(cwd)).expanduser()).resolve()
        except (ValueError, OSError, RuntimeError) as exc:
            return self._no(str(exc), " ".join(["run", str(what or ""), str(target or ""), *map(str, args if isinstance(args, (list, tuple)) else [args or ""])]).strip())
        built.wish = f"{what} {target or ''} {' '.join(map(str, args or ())) if not isinstance(args, str) else args}".strip() if kind != "command" else str(target)
        built.tests = built.tests or bool(re.search(r"\bunittest\b|\bpytest\b|\bnpm (?:run )?test\b|\bnode --test\b", built.text))
        self.seconds = self._seconds(seconds, build.SECONDS.get(kind, 60))
        self.gone = None
        good, told = self.ways.before(built)
        if told:
            return self._told(built, told)
        if good and (said := self._as_known(built, good)):
            return said
        ok, output = self.once(built)
        if ok:
            self._noted(self.ways.worked, built)
            return self.answer(built, True, output)
        why = sort.look(built.text, output, self.root, built.cwd)
        said = self.heal(built, output, why) if fix.may_mend(why) else self.answer(built, False, output, why)
        if not said.ok and not said.corrected:
            self._noted(self.ways.failed, built, why)
        return said

    def _own_tests(self) -> build.Built | None:
        """The command kept as "how the tests of this project run", where the app does not find them, or where the project has a file of its own for it."""
        try:
            kept = project_tools.tests_of(self.runner.base, self.project) if self.runner and self.project is not None else {}
        except Exception:                             # no memory
            return None
        if not kept:
            return None
        form = run_forms.Form(kept["command"], self.root / (kept.get("cwd") or ""))
        if not (form.thing.startswith("file:") and form.at and (form.cwd / form.at).is_file()):
            try:
                build.tests(self.root, "", self.windows)
                return None
            except ValueError:
                pass
        return build.Built(kept["command"], (self.root / (kept.get("cwd") or "")).resolve(), tests=True)

    def _noted(self, work, *args) -> None:
        try:
            work(*args)
        except Exception as exc:                      # book-keeping never stops the work
            self.log(f"DESK: how it ran could not be kept: {type(exc).__name__}: {exc}")

    def _told(self, built, text: str) -> Said:
        said = Said(f"NOT RUN: {text}")
        said.command, said.cwd, said.kind, said.whole, said.wanted = built.text, str(built.cwd), COMMAND, str(said), built.text
        return said

    def _as_known(self, built, good) -> Said | None:
        """The form that is known to work runs in place of the one that is known to fail. None = it does not work any more: the command runs as it was written."""
        new, had = build.Built(good.text, good.cwd, tests=built.tests, wish=built.wish), self.more
        self.more = {**had, "env": {**(had.get("env") or {}), **good.one["env"]}} if good.one.get("env") else had
        try:
            ok, output = self.once(new, built)
        finally:
            self.more = had
        why = None if ok else sort.look(new.text, output, self.root, new.cwd)
        if not ok and fix.may_mend(why):
            self._noted(self.ways.used, good, False)
            self.gone = good
            return self.answer(new, False, output, why, corrected=self.ways.note(built, good)) if fix.ran_already(new.text, why) else None
        if ok:
            self._noted(self.ways.used, good, True)
        return self.answer(new, ok, output, why, corrected=self.ways.note(built, good))

    # ---------- one run ----------
    def once(self, built, first=None) -> tuple[bool, str]:
        """Gate, run, look. (it worked, the whole output). first: the command this one was made from; the user is told so when he is asked."""
        refused = self.allowed(built, f"the app corrected this command; the model wrote: {first.text[:300]}" if first else "")
        if refused:
            return False, refused
        if self.cards:
            try:
                self.cards.before(built)
            except Exception as exc:                  # a card is a help, no condition
                self.log(f"DESK: no tool card: {type(exc).__name__}: {exc}")
        t0 = time.monotonic()
        ok, output = self._go(built, self.seconds)
        if self.cards:
            self.cards.after(built, output, time.monotonic() - t0)
        text = sort.clean(output)
        if not ok and not text.strip() and harmless("run_command", {"command": built.text}, output):
            ok, output = True, "(it searched and found nothing)"
        if not ok and ABSENT.match(text.strip()) and SEARCHES.match(built.text):      # "FAILED ... What it is: unsure" stood here 28 times; "it is not here" is what it had asked (12-27)
            ok, output = True, f"It is not there: {text.strip()}"
        if not ok and "DirectoryExist,Microsoft.PowerShell.Commands.NewItemCommand" in output and not re.search(r"[;|\n]", built.text.strip()):
            ok, output = True, "The folder is there already, nothing to do."
        if ok and built.tests and (sort.NONE.search(text) or re.search(r"^FAILED \((?:failures|errors)=|^=+ .*\b\d+ failed\b", text, re.M)):
            ok = False                                # "; echo done" hides it, and Python before 3.12 ends well with no test at all
        self.outputs.append(output)
        self.log(f"DESK: {'WORKED' if ok else 'FAILED'} {built.text}")
        return ok, output

    def allowed(self, built, more: str = "", asked: dict | None = None) -> str:
        """Everything goes through here first. "" = it may run, else why not. more: what he has to know when he is asked. asked: {"yes": bool}, for several commands that are one question to him."""
        if STOPS.search(built.text) and not self.strict:      # strict: his own switch for this decides
            return "NOT RUN: stopping programs is not allowed"
        try:
            protect(built.text)
            question = self.gate("run_command", {**self.more, "command": built.text, "cwd": str(built.cwd)})
        except NotRun as exc:
            if self.strict or not str(exc).startswith("Think twice"):
                return f"NOT RUN: {exc}"
            question = {"summary": str(exc)[18:].strip(), "detail": built.text}
        except Exception as exc:
            return f"NOT RUN: {exc}"
        if not question or asked and asked["yes"]:
            return ""
        if more:
            question = dict(question, summary=f"{question.get('summary')} ({more})", detail=built.text if built.text in str(question.get("detail")) else f"{built.text}\n{question.get('detail') or ''}".strip())
        said = self.yes(question)
        if isinstance(said, str) or not said:
            return said if isinstance(said, str) else f"NOT RUN: this needs the user's yes: {str(question.get('summary'))[:200]}"
        if asked is not None:
            asked["yes"] = True
        return ""

    def _go(self, built, seconds: int) -> tuple[bool, str]:
        """Runs what was allowed."""
        env = self.more.get("env")
        args = {**self.more, "command": build.real(built, self.windows), "cwd": str(built.cwd), "env": {"PYTHONDONTWRITEBYTECODE": "1", **(env if isinstance(env, dict) else {}), **({"AGENT_TYPED": self.typed} if self.typed and built.words else {})}, "seconds": max(1, min(seconds, int(self.left()) + 1))}
        opt = getattr(self.runner, "opt", None)
        if opt is not None:
            self.runner.opt = _Wide(opt, built.words is not None)
        try:
            return True, str(self.execute("run_command", args))
        except Exception as exc:
            return False, str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__}: {exc}"
        finally:
            if opt is not None:
                self.runner.opt = opt

    def quietly(self, built, seconds: int) -> tuple[bool, str]:
        """A command of the app's own (it asks a program for its help). The worker did not run it, so it is never told "you ran exactly this before"."""
        from . import runner
        more, chat = self.more, getattr(getattr(self.runner, "access", None), "chat_id", None)
        ran = runner._ran.get(chat) if isinstance(chat, str) else None
        before = dict(ran or {})
        self.more = {k: v for k, v in more.items() if k != "background"}
        try:
            return self._go(built, seconds)
        finally:
            self.more = more
            if isinstance(chat, str) and (ran := runner._ran.get(chat)) is not None:
                ran.clear()
                ran.update(before)

    def _seconds(self, wanted, usual: int) -> int:
        most, opt = MOST, getattr(self.runner, "opt", None)
        if self.strict and opt is not None:
            usual, most = max(usual, int(opt("run.seconds"))), int(opt("run.most"))
        try:
            return max(1, min(int(wanted or usual), most))
        except (TypeError, ValueError):
            return usual

    # ---------- mending ----------
    def heal(self, built, output: str, why=None) -> Said:
        """At most three tries, never the same twice, never one that does more than the first."""
        why = why or sort.look(built.text, output, self.root, built.cwd)
        if not fix.may_mend(why):
            return self.answer(built, False, output, why)
        first, first_out, first_why = built, output, why
        twice = fix.ran_already(built.text, why)
        if twice:
            return self.answer(built, False, output, why, note=f"Not mended by the app: {twice}.")
        seen, tried, asked, reason = {fix.Fix(built.text, built.cwd, "").key()}, [], self.ask is None, ""
        if self.gone:
            seen.add(self.gone.key())
            tried.append(self.gone.text)
        queue = [*self._known(built), *fix.by_code(built.text, built.cwd, self.root, why, self.windows, built.wish)]
        while len(tried) < TRIES and self.left() > 3:
            if not queue:
                if asked:
                    break
                asked = True
                one, reason = fix.by_model(self.ask, built.wish or first.text, first.text, first.cwd, self.root, sort.clean(first_out).strip(), first_why, tried, self.windows, self.cards.for_question(first) if self.cards else "")
                if one is None:
                    break
                queue = [one]
            one = queue.pop(0)
            if one.key() in seen:
                reason = reason or ("the mended command was one that had been tried" if one.by == "model" else "")
                continue
            seen.add(one.key())
            stop = fix.too_much(first.text, one.text, first.cwd, one.cwd, one.by != "code")
            if not stop and one.by != "code" and (gone := self.ways.not_here(first.text, one.text, one.cwd)):
                stop = f"{gone} is not on this PC"
            if stop:
                self.log(f"DESK: not tried, {stop}: {one.text}")
                reason = f"a mended command was not used, because {stop}"
                continue
            new = build.Built(one.text, one.cwd, one.words, tests=one.tests or built.tests, wish=built.wish)
            tried.append(one.text if one.cwd == first.cwd else f"{one.text} (in {one.cwd})")
            ok, out = self.once(new, first)
            now = None if ok else sort.look(new.text, out, self.root, new.cwd)
            if ok or now.kind == PROGRAM:             # it runs now; what it says about the program is the worker's
                return self._mended(first, new, one, ok, out, now, first_why)
            if self.strict and out.startswith("NOT RUN"):        # he said no, or he has to be asked first: nothing else is tried behind his back
                said = self.answer(new, False, out, now)
                said.held = f"The command you wrote ({first.text}) was wrong: {first_why.why}. The app would run this in its place: {new.text}" + ("" if new.cwd == first.cwd else f" (cwd: {new.cwd})")
                return said
            if now.kind == MISSING:
                return self.answer(new, False, out, now)
            if now.kind != NOT_ALLOWED and not fix.ran_already(one.text, now):      # a second mistake in the same line
                queue[:0] = fix.by_code(one.text, one.cwd, self.root, now, self.windows, built.wish)
            reason = now.why
        return self.answer(first, False, first_out, first_why, note=(f"The app tried {'; '.join(tried)}, that did not help" + (f": {reason}" if reason else "") + "." if tried else f"The app did not mend it: {reason}." if reason else ""))      # "It can not be mended here" stood under 49 answers; it was read as "nothing works on this PC" (12-27)

    def _known(self, built) -> list:
        """What helped before, for a command that has just failed."""
        out = [fix.Fix(good.text, good.cwd, good.why, good.words, good.tests, "card") for text, cwd, good in self.fixed if (text, cwd) == (built.text, built.cwd)]
        try:
            return out + (learn.known(built.text, built.cwd, self.root, self.project) if self.runner else [])
        except Exception:                             # no memory: no known fixes, the work goes on
            return out

    def _mended(self, first, new, one, ok: bool, output: str, now, why) -> Said:
        where = "" if new.cwd == first.cwd else f" in the folder {fix.folder_of(new.cwd, self.root) or self.root}"
        corrected = f"Corrected by the app: \"{first.text}\" was wrong ({why.why}). Right is: {new.text}{where} ({one.why}). Use this form from now on."
        self.fixed = [*(r for r in self.fixed if r[:2] != (first.text, first.cwd)), (first.text, first.cwd, one)]
        try:
            if not ok and not new.tests:              # it got further, but nothing shows that this was the right form
                return self.answer(new, ok, output, now, corrected=corrected)
            kept = learn.keep(first.text, one, first.cwd, self.root, self.project, getattr(self.runner, "opt", None), ok,
                              self.ways.facts(old := run_forms.Form(first.text, first.cwd), run_forms.Form(new.text, new.cwd), [{"form": first.text[:300], "why": why.why[:160]}], plain=one.by == "code" and bool(old.thing))) if self.runner else ""
            if ok and self.runner:
                word = learn_program.re.split(r"[\\/]", (new.text.strip().strip("&\"' ").split() or [""])[0])[-1]
                learn_program.found_out(self.runner.base, self.runner.access.trial, word, f"\"{first.text}\" was wrong ({why.why}). Right is: {new.text}")
            self.log(f"DESK: fix kept for {kept}" if kept else "DESK: fix not written down")
        except Exception as exc:                      # book-keeping never stops the work
            self.log(f"DESK: the fix could not be kept: {type(exc).__name__}: {exc}")
        return self.answer(new, ok, output, now, corrected=corrected)

    # ---------- the answer ----------
    def answer(self, built, ok: bool, output: str, why=None, note: str = "", corrected: str = "") -> Said:
        running = ok and re.match(r"It (?:opened a window|runs in the background)", output)
        where = "" if built.cwd == self.root else f"   (in the folder {fix.folder_of(built.cwd, self.root)})"
        rows = [f"{'WORKED' if ok else 'FAILED'}: {built.text}{where}{'   (it is still running)' if running else ''}", corrected]
        if not ok and why:
            rows.append(f"What it is: {why.kind}. {why.why[:1].upper()}{why.why[1:]}.")
        rows += [note, "" if output.startswith("NOT RUN") and why else say.part(output, built.tests, built.cwd if desk_projects.COMPILES.search(built.text) else None), built.why]
        if output.startswith("NOT RUN"):
            rows.append(output[:600])
        card = self.cards.lines(built, not ok and (not why or why.kind in (COMMAND, UNSURE))) if self.cards and not output.startswith("NOT RUN") else ""
        rows.append(card)
        said = Said("\n".join(r for r in rows if r))
        said.ok, said.command, said.cwd, said.kind, said.whole, said.corrected, said.card = ok, built.text, str(built.cwd), why.kind if why else "", output, corrected, card
        return said

    def _no(self, text: str, wanted: str = "") -> Said:
        said = Said(f"FAILED: nothing was run.\n{text}")
        said.kind, said.whole, said.wanted = COMMAND, text, wanted or "(no command)"
        return said
