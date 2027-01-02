"""Every chat with tools works this way: stands between core/agent_loop.py and the model, built on core/stack.py. No model is asked anything besides the work.
The loop calls: fit(messages, specs) before every turn, execute(name, args) or hand(call, args) for a call, ending(text) when the worker says it is finished.
The loop keeps the whole history; here lives the chat as the worker sees it. config/stack/<chat>.state.json = the place, config/stack/<chat>/ = whole answers, the chat as it was sent last, and what the checks know (core/stack_check.py)."""
from __future__ import annotations

import json
import re
import zlib
from pathlib import Path

from . import approvals, change_where, desk_run, find_text, flows, learn_program, live, options, plan_cards, plan_view, record, roadmap_chat, role_texts, runner, stack, stack_check, stack_kinds, stack_view, waits, steer
from .agent_loop import refused
from .chat_desk import ChatDesk
from .policy import NotRun

WANT = {"type": "string", "description": "What you look for in it: a name, a word, a|b. Only those parts come. You do not know the file: \"*\" shows what is in it."}
READS = {"find", "read_file", "look_again", "search_files", "web_fetch", "code"}
LONG, PAGES = 150, 10                          # more lines than this = parts or a list; so many pages of a file are searched
LABEL = re.compile(r"^\[(\w+), call \d+(: [A-Z ]+\])")
LINES = re.compile(r"\W*(?:lines?\s*)?(\d+)\s*(?:,|-|to|\.\.)\s*(\d+)\W*", re.I)      # want "5,20": the worker means lines
ONE = re.compile(r"\W*(?:lines?\s*)?(\d{1,5})(?:\s*[|,;]\s*(?:lines?\s*)?\d{1,5})*\W*", re.I)      # want "9" or "9|13": the lines with these numbers. It was taken for a text, and the worker thought all line numbers were wrong (12-27 20:27)
STOPPED = "NOT RUN: it was stopped before this ran."


class Reading:
    """What comes of a file: the parts he looks for, by plain code. "*" on a long file: what is in it. Asked once more right after, in the same job: the whole file, so nobody is ever locked out."""

    def __init__(self) -> None:
        self.shown = None

    def cut(self, got: str, more: str, want: str, path: str, at: int) -> str:
        """got: the answer of read_file. more: the pages after it, when the file is longer than one answer."""
        rows = re.findall(r"(?m)^[ \t]*(\d+)\| ?(.*)$", got + more)
        before, self.shown = self.shown, None
        if len(rows) <= LONG:
            return got
        every = bool(find_text.ALL.match(want))
        found = None if every else find_text.in_file([r[1] for r in rows], want)
        if found is not None:
            if len(found) >= len(rows) * .7:
                return got
            out, last = [], None
            for n in found:
                out += ["   ..."] * (last is not None and n != last + 1) + [f"{rows[n][0]}| {rows[n][1]}"]
                last = n
            return f"[{path}: {len(found)} of {len(rows)} lines, those for \"{want}\"]\n" + record.cut("\n".join(out), 24000)
        if before == (path.lower(), at):
            return got
        self.shown = (path.lower(), at)
        said = "" if every else f"\"{want}\": these words are not in the file. "
        return record.inside(got + more, path, len(rows), said)


class Checks(stack_check.Checks):
    """The checks with the commands of this chat: the same gate as everything else. Nobody is asked because of a check: what needs his yes, or is not allowed, is not run and counts as fine."""

    def __init__(self, root: str, runs, chat: str) -> None:
        self.runs, self.chat, self.held = runs, chat, False
        self.desk = desk_run.Desk(root, runs.execute, runs.gate, yes=lambda question: "NOT RUN: a check asks nobody", runner=runs, strict=True, learn=False, left=lambda: 0 if live.stopped() else 1e9)
        super().__init__(root, self.command)

    def command(self, what: str, target: str = "", args=()):
        if live.stopped():
            raise NotRun("it was stopped")
        ran, was = runner._ran.setdefault(self.chat, {}), (self.runs.state, self.runs.notes)
        before = dict(ran)
        try:
            said = self.desk.run(what, target, args)
        finally:                                      # the worker did not run this: it is not told "you ran exactly this before"
            ran.clear()
            ran.update(before)
            self.runs.state, self.runs.notes = was
        self.held = self.held or said.whole.startswith("NOT RUN")
        return said

    def before(self, name: str, args: dict) -> None:
        if name in stack_check.CHANGES and self.then is None:
            live.say("Before the first change: looking how the project's tests stand")
        super().before(name, args)
        live.say("")
        if live.stopped():                            # the tests can take a while: nothing is changed after his Stop
            raise NotRun("it was stopped")

    def check(self, node: dict):
        self.held = False
        live.say("Checking whether the step is really done")
        said = super().check(node)
        live.say("")
        if live.stopped():
            raise NotRun("it was stopped")            # the place does not move behind his back
        return (True, stack_check.NONE, "") if not said[0] and self.held and said[1] != "the file" else said


class Fit(ChatDesk):
    own = stack.NAMES                             # tools of the app itself: no switch, nobody is asked

    def __init__(self, base, chat: str, window: int, start: float = .7, down: float = .35, root: str = "", desk=None, project=None, planner=None, trial: bool = False, road=None) -> None:
        self.trial, self.road = trial, road or roadmap_chat.Road(base, chat, False)      # core/roadmap_chat.py
        self.of_project = project if callable(project) else lambda: project
        self.outside = None                           # core/outside_help.py, set by web/api_agent.py
        super().__init__(root, desk, project)
        self.checks_root = root
        self.planner = planner                        # core/planner.py, only in a test run
        self.base, self.id = Path(base), chat
        self.chat, self.taken, self.extra, self.turn, self.said = [], 0, 0, 0, {}      # chat: as the worker sees it; taken: so many of the loop's messages are in it; extra: tokens of the tools; turn: of the answers since it was sent
        self.folder = plan_view.folder(base, chat)
        self.file = self.folder.with_name(f"{self.folder.name}.state.json")
        self.opt = desk.opt if desk else options.Options({})
        self.make = lambda: stack.Stack(window=window or 32000, check=self.check if desk else None, keep=self.folder, start=start, down=min(down, start / 2), how=self.how, outside=lambda *a: bool(self.outside) and self.outside.want(a[1], a[0], a[2]))
        self.s, self.reading, self.loop = self.make(), Reading(), []
        self.until = lambda: next((w["says"] for i, w in waits.of_chat(self.base, self.id).items() if (h := self.s.held()) and h["id"] == i), "")
        if desk:
            self.hands = {*self.hands, change_where.NAME}      # it asks file by file, so the loop's own gate does not
        self.new_checks, self.opened = lambda: Checks(root or ".", desk, chat) if desk else None, None      # opened: the job the checks were told of last
        self.checks = self.new_checks()
        if planner:
            planner.keep = self.folder
        self.count = self.noted = self.off = 0        # tool answers in the loop's history; the last one written down; what is added to its number after the history was lost
        self.names, self.begun = [], False
        got = plan_view.load(self.file, {}) if chat else {}      # without a name nobody can come back to it
        self.came = bool(got.get("came"))                  # the job was brought here from another chat (core/project_jobs.py)
        try:
            self.s.back(got.get("stack") or {})
            if planner and not self.s.over:
                planner.again(self.s, got.get("plan"))
            self.noted, self.off = int(got.get("noted") or 0), int(got.get("off") or 0)
        except (ValueError, TypeError, AttributeError):       # a file that can not be read is no reason not to work
            self.s = self.make()
        if self.checks and chat:
            try:
                self.checks.back(plan_view.load(self.folder / "checks.json", {}))
            except (ValueError, TypeError, AttributeError):
                self.checks = self.new_checks()

    # ---------- the checks ----------
    def check(self, node: dict):
        return self.checks.check(node)

    def place(self) -> None:
        """The checks are told which job is open now, and which ones were closed."""
        if not self.checks:
            return
        here = self.s.here
        for id_ in reversed(list(self.checks.open)):
            node = self.s.get(record.number(id_))
            if node and node is not here and node["state"] not in (stack.WAITING, stack.OPEN):
                self.checks.end(node)
        if here and not self.s.over and here["id"] != self.opened:
            if not here["parent"] and str(here["id"]) not in self.checks.jobs and not self.s.kids(here) and not any(n is not here and n["state"] == stack.OPEN for n in self.s.kids(None)):
                self.checks = self.new_checks()       # another whole job: how the tests stood before it is looked at anew
            self.opened = here["id"]
            self.checks.begin(here)

    def few_pages(self, args: dict) -> str:
        """Research that is said to be finished, with hardly a page opened: told once. Pages of the steps under it count too."""
        node, step = self.s.here, re.search(r"\d+(?:\.\d+)*", stack.word(args, "step"))
        if self.s.over or self.road.only or not node or not step or step[0] != self.s.number(node) or not stack.word(args, "result") or stack.word(args, "found").lower().replace("_", " ") in ("no", "false", "not found", stack.NEEDLESS):
            return ""
        if self.known_way(node):
            return ""
        logs, todo = [], [node]
        while todo:
            one = todo.pop()
            logs += one["log"]
            todo += self.s.kids(one)
        said = stack_kinds.short({**node, "log": logs}, self.much(node)[0])
        node["told_pages"] = node.get("told_pages") or bool(said)
        return f"{said}\n{self.s.brief()}" if said else ""

    def how(self, node: dict) -> str:
        said, more = plan_cards.how(node, self.usual) if self.planner else self.usual(node), "\n".join(filter(None, (flows.adds(self.base).get(str(node.get("card") or ""), ""), flows.for_kind(self.base, str(node.get("card") or ""), self.of_project()))))
        said = role_texts.step(self.base, str(node.get("card") or ""), said)
        return f"{said}\nThe user's own additions for this kind of step:\n{more}".strip() if more and not node.get("short") else said

    def known_way(self, node: dict) -> bool:
        from . import timers
        return stack_kinds.known_way((self.s.path(node) or [node])[0]["what"], str(self.id).startswith(timers.MARK))

    def much(self, node: dict) -> tuple[int, int]:
        """Pages and minutes of a research. He said how much in his wish ("a little research"), not in this step of it: it counts here too."""
        pages, minutes, top = int(self.opt("web.deep_pages")), int(self.opt("web.deep_minutes")), self.s.path(node)[0]
        own = node is top or stack_kinds.DEEP.search(node["what"]) or stack_kinds.LITTLE.search(node["what"])
        return (pages, minutes) if own else stack_kinds.wanted(top["what"], pages, minutes)

    def usual(self, node: dict) -> str:
        if self.road.only or self.known_way(node):    # he lists things, nobody researches them now
            return ""
        pages, minutes = self.much(node)
        return stack_kinds.how(node, pages, minutes, str(self.opt("web.research")))

    def late(self, name: str) -> str:
        """Behind the answer of a web tool, once: the time he gives research is over."""
        node = next((n for n in reversed(self.s.path()) if stack_kinds.is_research(n["what"])), None) if name in stack_kinds.WEB and not self.s.over else None
        return stack_kinds.late(node, self.much(node)[1]) if node and not self.known_way(node) else ""

    # ---------- the tools ----------
    def specs(self, specs: list) -> list:
        rows = super().specs(specs)
        for x in rows:
            if x["function"]["name"] == "read_file":
                x["function"]["parameters"]["properties"]["want"] = WANT
                x["function"]["parameters"]["required"] = [*x["function"]["parameters"].get("required", []), "want"]
        at = next((n for n, x in enumerate(rows) if x["function"]["name"] == "edit_file"), None)
        if self.desk and at is not None:              # changing files is switched off: this too
            rows.insert(at, json.loads(json.dumps(change_where.SPEC)))
        return [*stack.specs(), *rows]

    def system(self, text: str) -> str:
        text = text.replace("search_files", "find").replace("run_command", "run").replace("to change edit_file", "to find and change in one go change_where, to change one place edit_file") if self.desk else text
        return text if stack.RULES in text else f"{text}\n\n{stack.RULES}"

    def number(self) -> int:
        """The number of the call that runs now: the same as in the label of its answer."""
        return sum(m.get("role") == "tool" for m in self.loop) + 1 + self.off

    def note(self, call: dict, got: str, whole: str = "") -> None:
        """Written down when it happens, not when the answer comes back: step_finished in the same turn moves the place."""
        n = self.number()
        self.s.rec.calls, self.noted = n - 1, n - self.off
        self.s.note(call, got, self.root)
        if whole:
            self.s.write(f"call-{n}.txt", whole)

    def words(self) -> None:
        said = next((str(m.get("content") or "") for m in reversed(self.loop) if m.get("role") == "assistant"), "")
        if said.strip():
            self.s.speak(said)

    def find(self, args: dict) -> str:
        return find_text.find(self.root or ".", str(args.get("what") or ""), str(args.get("where") or ""))

    def change(self, call: dict, args: dict):
        """Find, compare and edit in one request (core/change_where.py). Every file goes past the same gate, the same checks and the same undo as edit_file."""
        runner_, given, got = self.runner, json.loads(json.dumps(args)), "error: it was stopped"
        args["files"] = []
        try:
            look = yield from live.call(f"Looking for {str(args.get('what') or '')[:60]}", change_where.Look, self.root or ".", given, runner_.access)
            for path in look.paths():
                question = look.may(runner_, path)
                if question:
                    answer = yield from approvals.wait(question)
                    if answer is not True:
                        look.refuse(path, refused(question, answer))
            tests, paths = getattr(runner_, "checker", None), look.paths()
            if paths and self.checks:
                yield from live.call("Before the change", self.checks.before, change_where.NAME, {"files": look.files})
            for path in paths if tests else ():
                yield from tests.before("edit_file", {"path": str(path)})
            if live.stopped():
                raise NotRun("it was stopped")
            args["files"] = look.files                # stopped in the middle: it counts as changed
            yield from live.call("Changing", look.write, runner_)
            got = look.say()
            args.update(files=got.files, path=", ".join(got.files) or str(args.get("where") or args.get("what") or ""))
            for path in look.paths() if tests else ():
                tests.after("edit_file", {"path": str(path)})
        except Exception as exc:
            got = f"error: {exc}"
            raise
        finally:
            self.note({"name": change_where.NAME, "arguments": json.dumps({**given, "files": args["files"]}, ensure_ascii=False)}, str(got))
            if self.checks:
                self.checks.call(change_where.NAME, {"files": args["files"]}, str(got), bool(args["files"]))
        self.turn += len(got) // 3
        return got + (self.tag("edit_file") if got.files else "")

    def hand(self, call: dict, args: dict):
        self.words()
        self.held_back(call["name"], args)
        if call["name"] == change_where.NAME:
            return (yield from self.change(call, args))
        name, given, said = call["name"], json.loads(json.dumps(args)), None
        yield from live.call("Preparing the command", self.checks.before, name, given)
        try:
            got = yield from super().hand(call, args)
        except (NotRun, ValueError) as exc:
            got = str(exc)
            raise
        finally:
            said = self.results.pop(call["id"], None)
            if said is not None:                      # None: stopped before it ran
                self.note(said.call, said.for_note(got), said.all(got))
                if not said.whole.startswith("NOT RUN"):
                    yield from live.call("Looking which files it changed", self.checks.call, name, given, said.got, said.ok)
        return got + self.tag("run") + (self.planner.after(self.s, name, given, str(got)) if self.planner else "")

    def held_back(self, name: str, args: dict) -> None:
        """A red step, or a gate of the planner: that one is said once, the same call again is done."""
        if why := self.road.holds(name):
            raise NotRun(why)
        if self.s.held():
            self.note({"name": name, "arguments": json.dumps(args, ensure_ascii=False, default=str)}, "error: this step is red")
            raise NotRun(self.s.brief())
        if self.planner and (why := self.planner.before(self.s, name, args)):
            self.note({"name": name, "arguments": json.dumps(args, ensure_ascii=False, default=str)}, f"error: {why}")
            raise NotRun(why.removeprefix("NOT RUN: "))

    def execute(self, inner):
        def run(name: str, args: dict) -> str:
            self.words()
            if name in stack.NAMES:
                self.noted = self.number() - self.off
                got = (self.few_pages(args) if name == "step_finished" else "") or self.road.holds(name) or self.s.tool(name, args)
                self.place()
                self.show()
                self.keep_checks()
                return got
            if name == "roadmap":
                return self.on_the_road(args)
            if name in READS and self.turn and self.s.full(self.chat, self.extra + self.turn):
                raise NotRun("Your chat is full, so this was not read. It is cleared before your next turn: ask for it again then.")
            self.held_back(name, args)
            if name == "timer" and str(args.get("op") or "").lower() == "wait":
                return self.wait(args)
            call = {"name": name, "arguments": json.dumps(args, ensure_ascii=False, default=str)}
            if self.checks:
                self.checks.before(name, args)
            try:
                got = self.find(args) if name == "find" else self.read(inner, args) if name == "read_file" else inner(name, args)
            except Exception as exc:
                self.note(call, f"error: {exc}")
                if self.checks and not isinstance(exc, NotRun):
                    self.checks.call(name, args, f"error: {exc}", False)
                raise
            self.note(call, str(got))
            if self.checks:
                self.checks.call(name, args, got, True)
            self.turn += len(str(got)) // 3
            return f"{got}{self.tag(name)}{self.late(name)}"
        return run

    def on_the_road(self, args: dict) -> str:
        """The tool roadmap. op begin: this chat has a job now, and the planner is asked for it."""
        call = {"name": "roadmap", "arguments": json.dumps(args, ensure_ascii=False, default=str)}
        try:
            got = self.road.tool(args, self.s, self.planner and self.planner.begin)
        except ValueError as exc:
            self.note(call, f"error: {exc}")
            raise
        self.note(call, got)
        self.place()
        self.show()
        return got

    def wait(self, args: dict) -> str:
        """The model stops at its step until something is so (core/waits.py): the step is red until then."""
        got = waits.tool(self.base, args, self.id, self.s.here["id"], self.checks_root)
        self.s.here["hold"] = True
        self.note({"name": "timer", "arguments": json.dumps(args, ensure_ascii=False, default=str)}, got)
        self.show()
        return got

    def tag(self, name: str) -> str:
        """Behind the answer of what changes or runs something: the step it is at."""
        return self.s.tag(name)

    def read(self, inner, args: dict) -> str:
        want = str(args.pop("want", "") or "")
        given = args.get("start_line") or args.get("end_line")
        lines = None if given else LINES.fullmatch(want)
        if not given and not lines and ONE.fullmatch(want):
            some = sorted(max(1, int(n)) for n in re.findall(r"\d+", want))
            if some[-1] - some[0] <= 150:
                got = str(inner("read_file", {**args, "start_line": max(1, some[0] - 3), "end_line": some[-1] + 3}))
                if re.search(rf"(?m)^[ \t]*{some[0]}\|", got):
                    self.reading.shown = (str(args.get("path") or "").lower(), self.s.at)
                    return got + f"\n[These are the lines around line {want.strip()}. For the number as a text: want \"text {some[0]}\" with a word beside it.]"
        if lines:                                     # asked of the file itself: they may stand further down than one answer reaches
            first, last = sorted((max(1, int(lines[1])), max(1, int(lines[2]))))
            args, given, want = {**args, "start_line": first, "end_line": last}, True, ""
        got, path = str(inner("read_file", args)), str(args.get("path") or "")
        if given:                                     # he gave the lines: that is what he looks for
            self.reading.shown = (path.lower(), self.s.at)
            many = len(re.findall(r"(?m)^[ \t]*\d+\|", got)) > 200 and not find_text.ALL.match(want) and not LINES.fullmatch(want)
            return self.reading.cut(got, "", want, path, self.s.at) if many else got
        more, page = "", got
        for _ in range(PAGES):                        # one answer holds 24,000 characters: the words may stand further down
            at = re.search(r"\n\[Cut off here\. Go on with start_line (\d+)\.\]", page)
            if not at:
                break
            page = str(inner("read_file", {**args, "start_line": int(at[1])}))
            more += "\n" + page
        return self.reading.cut(got, more, want, path, self.s.at)

    # ---------- what the loop calls ----------
    def __call__(self, messages: list, specs: list) -> list:
        self.loop, self.extra, self.turn = messages, len(json.dumps(specs)) // 3, 0
        fresh = self.begin(messages) if not self.begun else None
        self.pick_up()
        self.s.until = self.until
        self.take(messages, fresh)
        if self.chat and self.chat[-1].get("role") == "user" and (told := "\n\n".join(x for x in (self.road.told(), "" if self.road.quiet else learn_program.begin(self.base, self.trial, self.s) or self.planner and self.planner.begin(self.s)) if x)):
            self.chat[-1] = {**self.chat[-1], "content": f"{self.chat[-1]['content']}\n\n{told}"}
        self.place()
        before = record.size(self.chat) + self.extra
        self.chat = self.s.fit(self.chat, self.extra)
        self.said = {"before": before, "after": record.size(self.chat) + self.extra}
        self.show()
        self.keep_chat()
        return list(self.chat)

    def due(self, messages: list, specs: list) -> bool:
        return self.begun and record.size(self.chat) + record.size(messages[self.taken:]) + self.extra > self.s.window * self.s.start

    def last(self) -> dict:
        return dict(self.said)

    def busy(self) -> bool:
        """Steps are open: then the loop leaves the tests alone."""
        return not self.s.over and any(self.s.kids(n) for n in self.s.path()[:1])

    def ending(self, text: str) -> tuple[str, str]:
        self.pick_up()
        if self.road.rest(text, self.s):
            self.show(running=False)
            return "", ""
        more, node = self.s.stopped(text), self.s.here
        self.place()
        if more:
            self.s.news = ""                          # the place stands in it already
        self.show(running=bool(more))
        if more or self.s.over or not node or text.strip().endswith("?") or node.get("pick") or self.s.held():
            return more, ""
        return "", f"\n\n(It stopped at step {self.s.number(node)}: {record.cut(node['what'], 120)}. Write \"go on\" and it takes up the work there.)"

    def kept_failing(self, name: str, error: str) -> str:
        """The same tool failed five times: with a plan the step gets another way first (once for each step), before he has to come."""
        node = self.s.here
        self.kicks = getattr(self, "kicks", 0) + 1    # and three times in one reply: a new plan makes new steps
        if not node or self.s.over or not node["parent"] or node.get("again") or self.kicks > 3:
            return ""
        node["again"] = True
        said = self.s.trouble(node, f"{name} kept failing: {record.cut(' '.join(error.split()), 300)}", f"{name} kept failing")
        self.place()
        self.show()
        return "" if self.s.held() else f"[check] This is an automatic note from the app, NOT the user. Stop trying variations of that call. {said}"

    def give_up(self, node: dict, why: str, result: str) -> str:
        """No outside help came: it goes on as it would have without asking."""
        said = self.s.trouble(node, why, result) if node["state"] == stack.OPEN and not self.s.over else self.s.brief()
        self.place()
        self.show()
        return said

    # ---------- the chat as the worker sees it ----------
    def begin(self, messages: list):
        """The first turn of a reply. The chat as it was sent last is taken up again, so nothing is cleared twice and the server's cache holds. Returns the number of his message that is new; None = all that comes is new."""
        self.begun = True
        his = [n for n, m in enumerate(messages) if record.by_him(m)]
        new = his[-1] if his else -1
        old = plan_view.load(self.folder / "chat.json", {})
        taken = old.get("taken")
        if self.s.nodes and type(taken) is int and 0 < taken <= len(messages) and old.get("mark") == self.mark(messages[:taken]):
            self.chat, self.taken = old["chat"], taken
            self.count = sum(m.get("role") == "tool" for m in messages[:taken])
            return None
        count = sum(m.get("role") == "tool" for m in messages)
        text = self.his(str(messages[new].get("content") or "")) if his else ""
        if self.s.nodes and not self.came and len(his) < 2 and (self.s.over or self.s.path()[0]["what"] != text.strip()):      # the chat begins anew
            self.s, self.off, self.checks, self.opened = self.make(), 0, self.new_checks(), None
            if plan_view.place(self.base, self.id).is_file():
                plan_view.save(plan_view.place(self.base, self.id), {})
        elif self.s.nodes:                            # the app was shut hard, or he changed an earlier message: the numbers of the calls go on
            self.off = max(0, self.s.rec.calls - count)
        self.noted = count
        if self.s.nodes and not self.s.over:          # the place says more than what is left of the chat
            self.chat = [{**m, "content": self.system(str(m.get("content") or ""))} for m in messages[:1] if m.get("role") == "system"]
            self.chat.append({"role": "user", "content": self.s.block().replace("because it was full", "because the work goes on in a new chat" if self.came else "because the app was started again", 1)})
            self.taken = max(new, 0)
            self.count = sum(m.get("role") == "tool" for m in messages[:self.taken])
            return -1 if len(his) < 2 and not self.came else new        # the very same message once more is no new one
        return new

    def take(self, messages: list, only: int | None) -> None:
        """What is new in the loop's history. only: the number of the one message of his that is news (-1 = none), None = every one."""
        self.road.his = [self.his(str(m["content"])) for m in messages if record.by_him(m)]
        for n in range(self.taken, len(messages)):
            m, role = dict(messages[n]), messages[n].get("role")
            if role == "tool":
                self.count += 1
                at = next((k for k, c in enumerate(self.names) if c[0] == m.get("tool_call_id")), None)      # a list: some servers give two calls the same id
                call = self.names.pop(at)[1] if at is not None else None
                text = str(m.get("content") or "")
                if self.count > self.noted:           # never came as far as execute(): he said no, or the arguments were no JSON
                    self.noted = self.count
                    self.s.rec.calls = self.count + self.off - 1
                    if call and call["name"] not in stack.NAMES:
                        self.s.note(call, f"error: {text}", self.root)
                elif call is None or not (self.folder / f"call-{self.count + self.off}.txt").is_file():
                    self.s.write(f"call-{self.count + self.off}.txt", text)
                if call and call["name"] in stack.NAMES and ": WORKED]\n" in text.split("\n")[0] + "\n":
                    text = text.split("\n", 1)[-1]    # "WORKED" above "you are at step 2, not 3" says two things
                m["content"] = LABEL.sub(rf"[\1, call {self.count + self.off}\2", text)
            else:
                for id_, _ in self.names:             # stopped in the middle of a turn: every call needs an answer
                    self.chat.append({"role": "tool", "tool_call_id": id_, "content": STOPPED})
                self.names = [(c.get("id"), c["function"]) for c in m.get("tool_calls") or ()]
                if role == "system":
                    m["content"] = self.system(str(m.get("content") or ""))
                elif record.by_him(m) and only in (None, n):
                    said = self.road.hear(self.his(str(m["content"])), self.s)
                    if said is not None:
                        self.s.say(said)
            self.chat.append(m)
        self.taken = len(messages)

    @staticmethod
    def his(text: str) -> str:
        """His own words, without what the app wrote under them."""
        return re.split(r"\n(?:__NOTE__|\[app note\]|<app)", text)[0].removeprefix(steer.PREFIX).strip()

    def pick_up(self) -> None:
        """His clicks in the plan."""
        with plan_view._lock:
            path = plan_view.fix_place(self.base, self.id)
            fixes = plan_view.load(path, [])
            if fixes:
                plan_view.save(path, [])
        if fixes:
            stack_view.apply(self.s, fixes)

    # ---------- kept ----------
    @staticmethod
    def mark(messages: list) -> int:
        return zlib.crc32(json.dumps([[m.get("role"), m.get("content")] for m in messages if m.get("role") != "system"], ensure_ascii=False).encode("utf-8", "replace"))

    def keep_chat(self) -> None:
        try:
            plan_view.save(self.folder / "chat.json", {"taken": self.taken, "mark": self.mark(self.loop[:self.taken]), "chat": self.chat})
        except (OSError, TypeError, ValueError):
            pass

    def keep_checks(self) -> None:
        """Not at every call: when the place moves, and at the end of a reply."""
        if self.checks:
            try:
                plan_view.save(self.folder / "checks.json", self.checks.state())
            except (OSError, TypeError, ValueError):
                pass

    def close(self) -> None:
        self.show(running=False)
        self.keep_checks()
        try:
            self.road.seen(self.s)
        except (OSError, ValueError):                 # showing never stops the work
            pass

    def show(self, running: bool = True) -> None:
        try:
            plan_view.save(self.file, {"stack": self.s.state(), "noted": self.noted, "off": self.off, **({"plan": self.s.walk.state()} if self.s.walk else {})})
            v = stack_view.view(self.s, record.size(self.chat) + self.extra + self.turn, running and not live.stopped())
            if v:                                     # an ordinary talk has no plan
                plan_view.save(plan_view.place(self.base, self.id), v)
        except (OSError, TypeError, ValueError):
            pass                                      # showing never stops the work
