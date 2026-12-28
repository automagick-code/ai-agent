"""The commands of the chat with tools go over the command desk (core/desk_run.py): the tools as the model sees them, the questions with Allow and Deny, and the answer it gets. Base of core/stack_chat.py, which knows the place in the work."""
from __future__ import annotations

import json
import queue
import re
import threading

from . import agent_tools, approvals, desk_run, desk_say, find_text, live
from .agent_loop import refused
from .errors import harmless
from .policy import NotRun


def _with_card(new: dict, old: dict) -> dict:
    """new takes the place of old, a tool of the app: what the card of old says (cards.describe put it behind the description) goes along."""
    own = next((s["function"]["description"] for _, s in agent_tools.SPECS if s["function"]["name"] == old["function"]["name"]), None)
    if own and old["function"]["description"].startswith(own):
        new["function"]["description"] += old["function"]["description"][len(own):]
    return new


class ChatDesk:
    def __init__(self, root: str, runner=None, project=None) -> None:
        """runner: core/runner.py of this chat, None = no commands. project: its number, or a function."""
        self.root, self.runner, self.asks, self.results = root, runner, queue.Queue(), {}      # results: id of a call -> what the command desk brought
        self.desk = desk_run.Desk(root or ".", runner.execute, runner.gate, yes=self._yes, runner=runner, project=project, strict=True, left=lambda: 0 if live.stopped() else 1e9) if runner else None
        self.hands = {"run", "run_command"} if runner else set()      # these calls go to hand(), and the gate is asked there

    def number(self) -> int:
        """The number of the call that runs now."""
        return self.runner.number + 1

    def specs(self, specs: list) -> list:
        specs = json.loads(json.dumps(specs))
        at = next((n for n, x in enumerate(specs) if x["function"]["name"] == "run_command"), None)
        if self.desk and at is not None:              # commands switched off: no run either
            run = json.loads(json.dumps(desk_run.SPEC))
            run["function"]["parameters"]["properties"]["why"] = {"type": "string", "description": "Only after the app said think twice."}
            specs[at] = _with_card(run, specs[at])    # ONLY this one: beside it the model wrote its own command lines 19 of 19 times (12-24)
        at = next((n for n, x in enumerate(specs) if x["function"]["name"] == "search_files"), None)
        if self.root and at is not None:
            specs[at] = _with_card(json.loads(json.dumps(find_text.SPEC)), specs[at])
        return specs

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
                if args.get("why") and "reason" not in box["question"]:
                    box["question"]["reason"] = " ".join(str(args["why"]).split())[:400]      # what it said itself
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

    @staticmethod
    def _remarks(outputs: list) -> str:
        """What the runner says beside the output and the desk leaves out: files an earlier try touched, a fix of the app, that it ran before."""
        rows = [m for text in outputs[:-1] for m in re.findall(r"^\[Files in [^\n]*\]$", text, re.M)]
        rows += re.findall(r"^\[(?:Automatic fix used|You ran exactly this)[^\n]*\]$", outputs[-1], re.M) if outputs else []
        return "".join(f"\n{r}" for r in dict.fromkeys(rows))
