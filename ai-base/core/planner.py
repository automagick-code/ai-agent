"""THE PLANNER IN A CHAT: when a plan is made, who is asked for it, and how it is kept. Only while "Test run" is on (core/home.py; his word 12-25 19:50); core/stack_chat.py calls it.
The plan itself: core/plan_text.py (new), core/plan_change.py (changed), core/plan_walk.py (walked). Each question to the model has an empty chat of its own and a short thinking; the worker's chat stays as it is."""
from __future__ import annotations

import json
import os
import re
import shutil
import urllib.request
from pathlib import Path

from . import gates, live, plan_cards, plan_text, plan_walk, stack

THINK, MOST = 512, 12000
WORD = re.compile(r"\bplan(?:s|ne|ned|ning)?\b|\bstep[- ]by[- ]step\b|\bworkflow\b", re.I)
PARTS = re.compile(r"[,;\n]|\.\s|\b(?:and then|then|after that|afterwards|and also|and)\b", re.I)
HERE = ("C:/Tools", os.environ.get("ProgramFiles", "C:/Program Files"), os.environ.get("LOCALAPPDATA", "") + "/Programs")


def wanted(text: str) -> bool:
    """Is it worth a plan? He says so, or the wish has many parts. Research alone is no plan (his word, 14:44). The planner itself may still answer NO PLAN."""
    text = " ".join(str(text).split())
    return bool(WORD.search(text)) or len(PARTS.findall(text)) >= 3 and len(text) > 80 or len(text) > 400


def ask(port: int, system: str, text: str, shape: dict | None = None, think: int = THINK, stop=live.stopped) -> dict:
    """{"text", "think"}. No slot is named, so the server takes a free one and the worker's stays filled."""
    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": text}], "stream": True, "max_tokens": MOST, "chat_template_kwargs": {"enable_thinking": True},
            "reasoning_budget_tokens": think, "reasoning_budget_message": "\n\nEnough. I write the answer now, with what I found out so far.\n"}
    if shape:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "plan", "schema": shape}}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    said = {"text": "", "think": ""}
    with urllib.request.urlopen(request, timeout=300) as response:
        for raw in response:
            if stop():
                raise ValueError("stopped")
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("data:") and line != "data: [DONE]":
                delta = (json.loads(line[5:]).get("choices") or [{}])[0].get("delta") or {}
                said["text"] += delta.get("content") or ""
                said["think"] += delta.get("reasoning_content") or ""
    return said


def here(name: str) -> str:
    """Where a program stands on this PC, by its plain name; "" = not found."""
    found = shutil.which(name)
    if found or len(name) < 3:
        return found or ""
    for top in HERE:
        try:
            hit = next((p for p in Path(top).iterdir() if p.is_dir() and re.match(rf"{re.escape(name)}(?![a-z])", p.name, re.I)), None)
        except OSError:
            continue
        if hit:
            return str(hit)
    return ""


class Planner:
    """One for each chat. port: of the loaded model."""

    def __init__(self, port: int, root: str, keep=None) -> None:
        self.port, self.root, self.keep = port, root, keep
        self.gates = gates.Gates(here)
        self.known = f"The PC runs {'Windows' if os.name == 'nt' else 'Linux'}. The worker can read and write files, run commands and Python, search and read the web, and has a clock for timers. Files of this job go to {root}."

    def _ask(self, system: str, text: str, shape: dict) -> dict:
        live.say("Looking whether the plan still fits")
        got = ask(self.port, system, text, shape)
        self._note(f"## {text.split('WHAT HAPPENED', 1)[-1].strip()[:600]}\n\nTHOUGHT: {got['think']}\n\nSAYS: {got['text']}\n")
        live.say("")
        return json.loads(got["text"])

    def _note(self, text: str) -> None:
        if self.keep:
            try:
                Path(self.keep).mkdir(parents=True, exist_ok=True)
                with (Path(self.keep) / "planner.md").open("a", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError:
                pass

    def begin(self, s) -> str:
        """A new wish of his: "" = it goes without a plan, else what is written under his message for the worker."""
        node = s.here
        if s.walk or s.over or not node or node["parent"] or s.kids(node) or node.get("asked_plan") or not wanted(node["what"]):
            return ""
        node["asked_plan"] = True
        live.say("Making a plan")
        try:
            got = ask(self.port, plan_text.system(self.known), node["what"])
        except (OSError, ValueError) as exc:          # no plan is no reason not to work
            s.event(f"PLANNER: no plan ({type(exc).__name__}: {exc})")
            return ""
        finally:
            live.say("")
        self._note(f"## THE PLAN for: {node['what'][:600]}\n\nTHOUGHT: {got['think']}\n\n{got['text']}\n")
        plan = plan_text.plan(got["text"], node["what"])
        if sum(len(g["cards"]) for g in plan["goals"]) < 2:
            return ""                                 # NO PLAN, or one step: the job itself
        plan_walk.Walk(s, plan, self._ask, self.known, self.gates)
        return plan_cards.start(s)

    def again(self, s, kept: dict | None) -> None:
        """The app was started again: the plan goes on where it stood."""
        if kept and s.nodes:
            plan_walk.Walk.back(s, kept, self._ask, self.known, self.gates)

    # ---------- the gates ----------
    def before(self, s, name: str, args: dict) -> str:
        at = s.walk.card(s.here) if s.walk and s.here else None
        said = self.gates.before(name, args, at[1]["card"] if at else "") if s.walk else ""
        if said:
            s.event(f"GATE: {stack.cut(said, 200)}")
        return said

    def after(self, s, name: str, args: dict, got: str) -> str:
        """Behind the answer: a fix goes into the workflow at once, not at the end of a step that may never end."""
        if not s.walk:
            return ""
        self.gates.after(name, args, got)
        flows = sorted(p.name for p in Path(self.root).glob("workflows/*.md")) if self.root else []
        fixes = self.gates.fixes
        if flows and fixes and not fixes[-1].startswith("(told) "):
            said, fixes[-1] = fixes[-1], "(told) " + fixes[-1]
            return f"\n[That worked after it had failed. Does it belong to a workflow (workflows/{', '.join(flows)})? Then write it in there now, before anything else: {said}]"
        return ""
