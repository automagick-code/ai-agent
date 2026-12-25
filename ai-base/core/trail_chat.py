"""The trail in the real chat (setting lang.way = "trail"): stands between core/agent_loop.py and the model. The loop keeps the whole history; here lives the chat as the worker sees it, clipped by items, with the plan behind it.
The loop calls: fit(messages, specs) before every turn, execute(name, args) for a call, ending(text) when the worker says it is finished. Nothing in here steers how the worker works."""
from __future__ import annotations

import json
import queue
import re
import threading
from pathlib import Path

from . import approvals, desk_run, desk_say, live, steer, trail, trail_find, trail_view
from .agent_loop import refused
from .errors import harmless
from .policy import NotRun

AGAIN = {"type": "function", "function": {"name": "look_again", "description": "Shows the whole answer of an earlier call that was put away to save space.", "parameters": {"type": "object", "required": ["call"], "properties": {"call": {"type": "integer"}}}}}
READS = {"find", "read_file", "look_again", "search_files", "web_fetch", "code"}
BAD = re.compile(r"\[[^\]\n]*: (?:FAILED|NOT RUN)\]|ERROR\b|NOT RUN\b")      # how an answer begins that went wrong (core/runner.py label), not a word somewhere in it


class Fit:
    def __init__(self, base: Path, chat: str, ask, window: int, start: float = 0.7, down: float = 0.4, root: str = "", desk=None, project=None) -> None:
        """desk: the runner of this chat. With it every command goes over the command desk (desk_run.py), and the tool "run" stands beside run_command. project: its number in the memory, or a function."""
        self.setup(base, chat, root, desk, project, ask)
        self.file = self.base / "config" / "trail" / f"{chat}.state.json"
        self.t = trail.Trail(ask, window=window or 32000, start=start, down=down)
        self.t.doing = live.say
        try:
            self.t.back(json.loads(self.file.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):      # a file that can not be read is no reason not to work
            self.t = trail.Trail(ask, window=window or 32000, start=start, down=down)

    def setup(self, base, chat: str, root: str, desk, project, ask) -> None:
        """What every way with a free worker needs (core/stack_chat.py too): the chat, and the command desk."""
        self.base, self.id, self.root = Path(base), chat, root
        self.chat, self.taken, self.extra, self.turn, self.said, self.live = [], 0, 0, 0, {}, True
        self.runner, self.asks, self.results = desk, queue.Queue(), {}      # results: id of a call -> what the command desk brought
        self.desk = desk_run.Desk(root or ".", desk.execute, desk.gate, yes=self._yes, ask=ask, runner=desk, project=project, strict=True, left=lambda: 0 if live.stopped() else 1e9) if desk else None
        self.hands = {"run", "run_command"} if desk else set()

    # ---------- what the loop calls ----------
    def specs(self, specs: list) -> list:
        specs = json.loads(json.dumps(specs))
        for x in specs:
            if x["function"]["name"] == "read_file":  # he says what he looks for, only those lines come
                x["function"]["parameters"]["properties"]["want"] = trail.WANT
                x["function"]["parameters"]["required"] = [*x["function"]["parameters"].get("required", []), "want"]
        at = next((n for n, x in enumerate(specs) if x["function"]["name"] == "run_command"), None)
        if self.desk and at is not None:              # commands switched off: no run either
            run = json.loads(json.dumps(desk_run.SPEC))
            run["function"]["parameters"]["properties"]["why"] = {"type": "string", "description": "Only after the app said think twice."}
            specs[at] = run                           # ONLY this one: beside it the model wrote its own command lines 19 of 19 times (12-24)
        at = next((n for n, x in enumerate(specs) if x["function"]["name"] == "search_files"), None)
        if self.root and at is not None:
            specs[at] = trail_find.SPEC
        return [*specs, AGAIN]

    # ---------- commands ----------
    def _yes(self, question: dict):
        """On the side thread of a command: hands the question to hand(), which shows it, and waits for his answer."""
        box = {"question": question, "answer": False, "there": threading.Event()}
        self.asks.put(box)
        while not box["there"].wait(0.5):
            if live.stopped():
                return False
        return box["answer"]

    def hand(self, call: dict, args: dict):
        """Generator, in place of live.call: runs a command over the desk and shows the desk's questions with Allow / Deny.
        call and args are changed to what really ran, so the card, the learning and the record speak of that. Fails like every tool: NotRun, ValueError."""
        what = " ".join(str(args.get(k) or "") for k in ("command", "what", "target")).strip()[:80]
        work = live.call(f"Running {what}", self.desk.call, call["name"], dict(args))
        before = len(self.desk.outputs)
        try:
            while True:
                try:
                    event = next(work)
                except StopIteration as done:
                    said = done.value
                    break
                try:
                    box = self.asks.get_nowait()
                except queue.Empty:
                    yield event
                    continue
                answer = yield from approvals.wait(box["question"])
                box["answer"] = True if answer is True else refused(box["question"], answer)
                box["there"].set()
        finally:
            work.close()                              # Stop: the side thread is told, so nothing more is started
        self.results[call["id"]] = said
        call["name"] = "run_command"
        args.clear()
        args.update({"command": said.command, "cwd": said.cwd} if said.command else {"command": said.wanted})
        if said.whole.startswith("NOT RUN: "):
            raise NotRun(said.whole[9:] + (f"\n{said.held}" if said.held else ""))
        text = str(said)
        if not said.ok and said.command and harmless("run_command", {"command": said.command}, said.whole):
            said.ok, text = True, f"There was nothing to find: {said.command}\n{desk_say.part(said.whole, False)}"
        text += self._remarks(self.desk.outputs[before:])
        if said.shortened:
            text += f"\n[shortened: look_again with call {self.number()} shows all of it]"
        if not said.ok:
            raise ValueError(text)
        return text

    def number(self) -> int:
        return self.runner.number + 1

    @staticmethod
    def _remarks(outputs: list) -> str:
        """What the runner says beside the output and the desk leaves out: files an earlier try touched, a fix of the app, that it ran before."""
        rows = [m for text in outputs[:-1] for m in re.findall(r"^\[Files in [^\n]*\]$", text, re.M)]
        rows += re.findall(r"^\[(?:Automatic fix used|You ran exactly this)[^\n]*\]$", outputs[-1], re.M) if outputs else []
        return "".join(f"\n{r}" for r in dict.fromkeys(rows))

    def find(self, args: dict) -> str:
        """The tool "find": the app searches the project itself, a model is asked only when no word of it stands anywhere."""
        def ask(question, shape):
            self.t.doing(f"Not found word for word: where could \"{str(args.get('what'))[:60]}\" be?")
            return self.t.put(question, shape)
        return trail_find.find(self.root or ".", str(args.get("what") or ""), str(args.get("where") or ""), ask)

    def execute(self, inner):
        def run(name: str, args: dict) -> str:
            if name in READS and self.turn and self.t.full(self.chat, self.extra + self.turn):
                raise ValueError("Your chat is full, so this was not read. Work on ONE item now with what you have; read this when you need it for that item.")
            if name == "look_again":
                got = self.t.kept.get(trail.number(args.get("call")))
                if not got:
                    raise ValueError("There is no call with this number, or it is from an earlier run. Read the file anew.")
                if desk_run.WHOLE in got:             # a command may have said a megabyte: at most a quarter of the window
                    got = desk_say.cut(got, max(8000, self.t.window * 3 // 4))
            elif name == "find":
                got = self.find(args)
            else:
                want = str(args.pop("want", "") or "") if name == "read_file" else ""
                got = inner(name, args)
                if want:
                    got = self.t.focus(str(got), want, str(args.get("path") or ""))
            self.turn += len(str(got)) // 3
            return got
        return run

    def __call__(self, messages: list, specs: list) -> list:
        self.extra, self.turn = len(json.dumps(specs)) // 3, 0
        trail_view.pick_up(self.base, self.id, self.t)
        self.take(messages)
        before = trail.size(self.chat) + self.extra
        self.chat = self.t.fits(self.chat, self.extra)
        self.said = {"before": before, "after": trail.size(self.chat) + self.extra}
        self.show()
        return self.t.sent(self.chat)

    def due(self, messages: list, specs: list) -> bool:
        return trail.size(self.chat) + trail.size(messages[self.taken:]) + self.extra >= self.t.window * self.t.limit()

    def last(self) -> dict:
        return dict(self.said)

    def busy(self) -> bool:
        return bool(self.t.open())

    def ending(self, text: str) -> tuple[str, str]:
        self.t.words(text)
        trail_view.pick_up(self.base, self.id, self.t)
        more = self.t.finished()
        self.show(running=bool(more))
        if more:
            return more, ""
        left, still = ([i for i in some if not i.get("told")] for some in ([i for i in self.t.items if i["state"] == "taken as done"], self.t.open()))
        for i in [*left, *still]:
            i["told"] = True
        return "", "".join(f"\n\n({said}: " + "; ".join(i["short"] for i in some) + ")" for said, some in (("Changed, but nothing showed that it works", left), ("Still open", still)) if some)

    def close(self) -> None:
        self.show(running=False)

    # ---------- the chat as the worker sees it ----------
    def take(self, messages: list) -> None:
        """What is new in the loop's history comes in; calls and answers go into the record."""
        new, self.taken = messages[self.taken:], len(messages)
        first, wants, start, names = not self.chat, False, len(self.chat), []
        if first:                                     # the number of a call is the same here, in its answer and in the plan
            old = max((n for n, m in enumerate(new) if m.get("role") == "user"), default=0)
            self.t.renumber(sum(m.get("role") == "tool" for m in new[:old]))
        last_user = max((n for n, m in enumerate(new) if m.get("role") == "user"), default=-1)
        older, whole = 0, {}
        for n, m in enumerate(new):
            m = dict(m)
            if self.desk and m.get("role") == "system" and isinstance(m.get("content"), str):
                m["content"] = m["content"].replace("search_files", "find").replace("run_command", "run")      # the tools have other names here
            if m.get("tool_calls"):
                names = [(c.get("id"), c["function"]) for c in m["tool_calls"]]      # a list: some servers give two calls the same id
                start = len(self.chat)
                if not first or n > last_user:
                    self.t.words(str(m.get("content") or ""))
                    m["_calls"] = tuple(range(self.t.calls + 1, self.t.calls + 1 + len(names)))
            elif m.get("role") == "tool" and (not first or n > last_user):
                text = str(m.get("content") or "")
                at = next((k for k, c in enumerate(names) if c[0] == m.get("tool_call_id")), None)
                call = names.pop(at)[1] if at is not None else {"name": "?", "arguments": "{}"}
                said = self.results.pop(m.get("tool_call_id"), None)
                if said is None:
                    wants = self.t.note(call, ("error: " if BAD.match(text) else "") + text, self.root) or wants
                else:                                 # the record gets the command that really ran; a mended one is no failure
                    failed = self.t.note(said.call, said.for_note(text), self.root)
                    wants = failed and not said.whole.startswith("NOT RUN") or wants
                    whole[self.t.calls] = said.all(text)
                m["_call"] = self.t.calls
            elif m.get("role") == "tool":                 # of an earlier message
                older += 1
                m["_call"] = older
                self.t.kept.setdefault(older, str(m.get("content") or ""))      # so look_again finds it after a restart
            elif m.get("role") == "user" and (n == last_user if first else True) and trail.by_him(m):
                self.t.heard(self.his(str(m.get("content") or "")))
            self.chat.append(m)
        if any(m.get("role") == "tool" for m in new) and not first:
            last = next((r for r in reversed(self.t.rows) if r["run"]), None)
            self.chat = self.t.after(self.chat, wants and bool(last and last["bad"]), start)      # when the next command of the same turn worked, there is no trouble to look at
        self.t.kept.update(whole)                     # only now: after() knows a failure by the short answer

    @staticmethod
    def his(text: str) -> str:
        """His own words, without what the app wrote under them."""
        return re.split(r"\n(?:__NOTE__|\[app note\]|<app)", text)[0].removeprefix(steer.PREFIX).strip()

    def show(self, running: bool = True) -> None:
        try:
            trail_view.publish(self.base, self.id, self.t, self.chat, running=running, more=self.extra)
            trail_view.save(self.file, self.t.state())      # whole or not at all: half a file would lose the plan
        except (OSError, TypeError, ValueError):
            pass                                      # showing never stops the work
