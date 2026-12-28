"""THE STACK (his word, 12-24 19:32): strict between jobs, free inside one. The app owns the place where the worker is; no model is ever asked whether something is done, what a message means, or whether it lost its way.
The place moves only when the worker says step_finished, add_steps or need_first, or when he clicks. Clearing the chat goes only by how full it is; after it the whole place stands at its beginning.
Used by core/stack_chat.py (the real chat) and tasks/stack_try.py. The checks: core/stack_check.py."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import own_words, stack_also, step_before
from .record import NOTE, Record, by_him, cut, size

WAITING, OPEN, DONE, MISSED, SKIPPED = "waiting", "open", "done", "not done", "skipped"
YES, NO, NEEDLESS = "yes", "no", "not needed"
HISTORY, LOG, RESULT = .12, .10, 700                  # parts of the window; characters of a result
SAME, STUCK, ROW, NUDGES = 3, 3, 3, 3                 # same failure so often = stuck; stuck so often = not done; so many jobs in a row not done = stop; so many reminders without a call = back to the user
MANY, DEEP = 200, 20                                  # steps in one call; levels under the whole job
RULES = ("How to work here: you always have ONE job, the app keeps your place and tells you where you are. Inside of a job you are free: look, change, try, mend what comes in the way.\n"
         "- The work has several parts, or is a list: call add_steps first, then do only the step you are at. A thing that is done in one go needs no steps.\n"
         "- A step is complete: call step_finished with what you found or made. That moves you on. Do only the step you are at. Your work has done other open steps along with it all the same: name each of them in \"also\" with what was done for it, they are closed together and never done a second time.\n"
         "- Something else must be done before you can go on, and it is a job of its own: need_first.\n"
         "- Look only at what THIS step needs; the other steps have their own turn.\n"
         "- Your chat is cleared from time to time. Nothing is lost: your place, the results and what you did are shown again.\n"
         "- A fault that stands in the way of your step belongs to the step: mend it. Do not weigh for long whether you may.\n"
         "- Something that finished programs do well (take a program apart, convert a kind of file, drive another program): look on the web which one is usual, then whether it is here, before you write your own. It is not here: ask the user whether to get it, and say what you would do without it.\n"
         "- Your thinking is not kept, only what you say. When you find something out, say it in one sentence beside your next call: what it is and where.")


def spec(name: str, about: str, **props) -> dict:
    need = [k for k, v in props.items() if not v.pop("free", False)]
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {"type": "object", "required": need, "properties": props}}}


def specs() -> list[dict]:
    text = {"type": "string"}
    return [
        spec("step_finished", "The step you are at is complete. The app notes the result and gives you the next step.", step={**text, "description": "The number of the step you are at, for example 4.2 (0 = the whole job)"},
             looked_for={**text, "description": "What this step had to bring, in a few words"}, result={**text, "description": "What you found or made: names, numbers, files, commands that work. Later steps see only this."},
             found={"type": "string", "enum": [YES, NO, NEEDLESS], "description": "yes = it is there, or you looked and it is otherwise than the step says (say in result what is so). no = you can not do it. not needed = it turned out that nobody needs it (say why in result)"},
             also={"type": "array", "free": True, "description": "Only when this work has really done other open steps too: each of them, so that nothing is done twice. Not a step that asks the user or waits for something", "items": {"type": "object", "required": ["step", "result"], "properties": {
                 "step": {**text, "description": "Its number"}, "result": {**text, "description": "In a few words what was done for it, also what the user wished there"}}}}),
        spec("add_steps", "Splits the job you are at into steps, in the order they are to be done. Small things in the same file belong together in ONE step (name each of them, with its number). You begin with the first.", steps={"type": "array", "items": {"type": "object", "required": ["what"], "properties": {
            "what": {**text, "description": "One thing to do, so that it is understood alone"}, "alone": {"type": "boolean", "description": "true = it does not depend on the other steps"}}}}),
        spec("need_first", "Something else must be done before the step you are at can go on, and it is a job of its own. You do that one, then the app brings you back here.", what=dict(text)),
        spec("look_again", "Shows the whole answer of an earlier call, or everything about a finished step.", call={"type": "integer", "free": True}, step={**text, "free": True}),
    ]


def word(args: dict, key: str) -> str:
    """What the worker wrote there, whatever type it is: 0 is an answer too."""
    return "" if args.get(key) is None else str(args[key]).strip()


NAMES = {"step_finished", "add_steps", "need_first", "look_again"}
GO = re.compile(r"^\W*(?:yes|ok(?:ay)?|go|go on|go ahead|continue|do it|fine|good|sure|y)\b.{0,25}$", re.I | re.S)
REFUSES = re.compile(r"\b(?:(?:was|were|is|are)(?:n't| not|n\u2019t| never) (?:part of|in) (?:your|the|what you)|(?:you|the user)(?: have)? (?:never|did not|didn't|didn\u2019t) ask(?:ed)?|never asked for|not (?:something |what )you asked|(?:extra|added) steps? (?:that|which|about))\b", re.I)
LEFT = re.compile(r"\b(?:you (?:decide|choose|pick)|up to you|your (?:choice|call|decision)|whatever you (?:think|want|like|prefer)|(?:take|do|use) (?:the simplest|what(?:ever)? you think|whichever)|i (?:do not|don.?t) (?:care|mind) (?:which|how|what)|surprise me)\b", re.I)      # he left it to the model
WAITS = re.compile(r"\bneeds? (?:the user|him|he) to (?:name|choose|pick|decide|say|allow)\b|\b(?:wait(?:ing|s)?|blocked)\b[^.;]{0,30}\b(?:user|you|your|his|him|he)\b|\b(?:needs?|until|pending) (?:the user|his|your)(?:['\u2019]s)? (?:answer|reply|decision|choice|word)|\bwrote (?:him |the user |you )?(?:the|a|my) question\b", re.I)
SHALL = re.compile(r"\b(?:want me to|shall i|should i|would you like me to|ready for me to|may i|can i)\s+(?:now\s+)?(?:continue|go on|proceed|carry on|keep going|move on|start with (?:step|the next))\b[^?\n]*\?\W*$", re.I)
SHOWN = "What you wrote is on the user's screen. This is a note of the app, he has not answered."      # it said "The user has your answer": in 20 thoughts of the night of 12-26 the worker took that for an answer OF the user and looked for it
OFFER = re.compile(r"\b(?:anything (?:else|specific)|something (?:else|specific|you(?:'d|\u2019d| would)? (?:like|need|want))|(?:help|assist)(?: you)? with)\b[^?\n]*\?\W*$", re.I)
TAIL = re.compile(r"\?[\"'*_)\]]*\s*(?:\([^?]*\)\W*|(?:\n+\s*(?:[-*\u2022]|\d+[.)]|[A-D][.)])\s[^\n]*)+\W*)$")      # "What shall I take? (Options: ...)" or a list of the choices behind it


def asks_him(text: str) -> bool:
    """Its text ends with a question to him, also when the choices stand behind it. Else the app pushed it on, and it wrote the question again (fake_mp3, fake_labels 12-27)."""
    text = str(text or "").strip()
    return text.rstrip("*_`\"' ").endswith("?") or bool(TAIL.search(text))


LONG_STEP = 30             # with a plan: so many commands and changes in one step, then it is asked what is still missing
LONG_JOB = 10              # a job without steps: so many commands and changes, then it is asked whether it goes in circles
# 12-26, d1-wrong1: 33 calls in 18 minutes for "which one of them was it"; from the 8th on every count said the same (all four), and it looked for a hidden meaning
CIRCLING = ("\n[{} commands and changes in this small job. Do the last ones say the same as those before? Then that is the answer, also when it is otherwise than the user thinks: "
            "do not count it again another way and do not look for a hidden meaning. Write it where he asked for it, tell him, and stop.]")
SMALL_LOOK, AGAIN = 8, 6   # a job without steps: so many calls in a row and nothing written, then after every six more
# 12-26, ev_all_four again: the 7th call had the answer (all four), the next 12 looked for "what is unique", because the question said "one person"
LOOKED = ("\n[{} looks in this small job and nothing is written. The user can be wrong about his own files: he may say one where there are several, or something that is not there. Does what you found already say how it is? "
          "Then that is the answer, there is no hidden meaning. Write how it really is where he asked for it (the true answer goes into the file, never nothing), tell him where it is otherwise than he thought, and stop. "
          "Look further only for something you can name.]")
LONG_LOOK = 40             # so many calls in one step without a change: the app says once more, in other words, to close it


class Stack:
    """check(node) -> (fine, name, error text) or None. keep: a folder for whole answers and results, None = only in memory. how(node) -> own instructions for a kind of job, or ""."""

    def __init__(self, window: int = 100000, check=None, keep=None, start: float = .7, down: float = .35, log=lambda text: None, how=lambda node: "", look_back: bool = False, outside=lambda node, why, result: False) -> None:
        self.look_back = look_back
        self.outside = outside                        # core/outside_help.py: True = an outside model is asked before the step is given up
        self.how, self.window, self.check, self.keep, self.start, self.down, self.log = how, window, check, Path(keep) if keep else None, start, down, log
        self.nodes, self.at, self.events, self.clears, self.nudges, self.asked, self.over = [], 0, [], 0, 0, False, False
        self.rec, self.words = Record(), ""        # rec: writes down what was done, asks nobody
        self.lists: list = []                         # lines of the lists it has read, word for word (core/own_words.py)
        self.missed = 0                               # jobs in a row that were not done
        self.made: list = []                          # which call changed which files, and how the tests ran (core/step_before.py)

    def event(self, text: str) -> None:
        self.events.append({"after_call": self.rec.calls, "at": self.at, "what": text})
        self.log(f"\n>>> APP: {text}\n")

    # ---------- the tree ----------
    def get(self, id_):
        near = self.nodes[id_ - 1] if type(id_) is int and 0 < id_ <= len(self.nodes) else None      # they are numbered in order
        return near if near and near["id"] == id_ else next((n for n in self.nodes if n["id"] == id_), None)

    @property
    def here(self) -> dict | None:
        return self.get(self.at)

    def kids(self, node) -> list[dict]:
        up = node["id"] if node else 0
        return [n for n in self.nodes if n["parent"] == up]

    def path(self, node=None) -> list[dict]:
        out, n = [], node or self.here
        while n:
            out.insert(0, n)
            n = self.get(n["parent"])
        return out

    def number(self, node) -> str:
        """1.4.2: the third 2 is the second job under 1.4. The top job is 0."""
        way = self.path(node)[1:]
        return ".".join(str(self.kids(self.get(n["parent"])).index(n) + 1) for n in way) or "0"

    def add(self, parent: int, what: str, by: str, **more) -> dict:
        node = {"id": max((n["id"] for n in self.nodes), default=0) + 1, "parent": parent, "what": " ".join(str(what).split()) if by != "him" else str(what).strip(), "opened_by": by, "alone": False, "state": WAITING, "result": "", "found": "",
                "looked_for": "", "said": [], "log": [], "clears": 0, "stuck": 0, "fails": {}, "again": False, "words": "", "told_big": False, "since": 0, **more}
        self.nodes.append(node)
        return node

    def go_to(self, node: dict) -> None:
        before = self.here
        if before and before is not node:
            before["words"] = self.words
        for up in self.path(node):
            up["state"] = OPEN
        self.at = node["id"]
        self.event(f"PLACE {self.number(node)}: {cut(node['what'], 120)}")

    def open_under(self, node: dict) -> dict:
        """The first open place in a branch: a job with open ones under it is never the place itself, else closing it would swallow them."""
        while below := next((k for k in self.kids(node) if k["state"] in (WAITING, OPEN)), None):
            node = below
        return node

    def other_than(self, node: dict) -> bool:
        return any(n["state"] == OPEN and not n.get("halted") and n is not node for n in self.kids(None))

    def other(self) -> dict | None:
        """Another whole job he left by a click, not one that was stopped."""
        return next((n for n in self.kids(None) if n["state"] == OPEN and not n.get("halted")), None)

    # ---------- what he says and clicks ----------
    def say(self, text: str) -> None:
        """No sorting: the first message is the job, every other one belongs to the place where the worker is now."""
        self.nudges, self.asked = 0, True
        stopped = next((n for n in reversed(self.kids(None)) if n.get("halted")), None) if self.over and self.kids(None) and self.kids(None)[-1].get("halted") else None
        if stopped:                                   # it had stopped at three jobs in a row: whatever he says now belongs to that work, and every missed step gets its tries again
            for n in self.nodes:
                if n["state"] == MISSED and self.path(n)[0] is stopped and self.get(n["parent"])["state"] in (WAITING, OPEN):
                    n.update(state=WAITING, stuck=0, fails={}, again=False)
            self.over, self.missed, stopped["halted"] = False, 0, False
            stopped["said"].append(str(text).strip())
            for up in self.path(place := self.open_under(stopped)):
                up["state"] = OPEN
            self.go_to(place)
            self.news = "The user has answered, the work goes on."
            return
        if not self.nodes or self.over:               # the job before is over: a new one beside it, its result stays to be seen
            self.over, self.missed, self.walk = False, 0, None      # a plan belongs to one whole job
            self.go_to(self.add(0, text, "him"))
        else:
            self.here["said"].append(str(text).strip())
            red = self.held()
            if red and not str(text).strip().endswith("?"):      # a question of his is answered, the step stays red
                red["hold"] = False
                self.news = "The user has looked and answered, the work goes on."
            if GO.match(str(text)) and (self.here.get("pick") or WAITS.search(f"{self.here['what']} {self.words}")):
                self.news = "The user leaves the choice to you: take what you would recommend, with what is on this PC when that will do, say in one sentence what you took, and go on. Do not ask that again."      # "go on" to a question, and it answered that it will not choose for him (12-26)
            if self.walk and not self.here.get("pick") and not (red and GO.match(str(text))):
                self.walk.said(str(text).strip())
            self.event(f"he says, at {self.number(self.here)}: {cut(text, 100)}")

    until = staticmethod(lambda: "")                  # what the app itself waits for at the red step, in words (core/waits.py)

    def held(self) -> dict | None:
        """The step he switched to red: it, or one above it. Nothing is done there before he has said something."""
        return next((n for n in self.path() if n.get("hold")), None) if self.here and not self.over else None

    def click(self, id_: int) -> bool:
        """He chooses a job in the plan. The one that was open keeps all it has."""
        node = self.get(id_)
        node = node and self.open_under(node)
        if not node or node is self.here and not self.over:
            return False
        for up in self.path(node):
            if up["state"] not in (WAITING, OPEN) or up is node:
                up.update(stuck=0, fails={}, again=False)      # chosen by him: it gets all its tries again
            up.update(state=OPEN, halted=False)
        self.over, self.missed, self.nudges = False, 0, 0
        self.go_to(node)
        self.news = "The user moved you to another step."
        return True

    def drop(self, id_: int) -> bool:
        node = self.get(id_)
        if not node or not node["parent"] or node["state"] not in (WAITING, OPEN):      # what is closed keeps its result
            return False
        was = not self.over and any(n is node for n in self.path())
        self.shut(node, SKIPPED, "the user took it out")
        if was:
            self.nudges = 0
            self.move_on(node)
            self.news = "The user took a step out."
        return True

    def move(self, id_: int, to: int, where: str) -> str:
        """He drags a step before, after or under another one, with all it holds. "" = done, else why not."""
        node, at = self.get(id_), self.get(to)
        if not node or not at or node is at or node in self.path(at):
            return "It can not go there."
        up = at if where == "under" else self.get(at["parent"])
        if not node["parent"] or not up or node.get("part") or up.get("part") or at.get("part"):
            return "The small steps of the app stay where they are."
        if up["state"] not in (WAITING, OPEN) and node["state"] in (WAITING, OPEN):
            return "That part is closed already."
        if node.get("card") in ("goal", "later") and up["id"] != node["parent"]:
            return "A goal can only change places with other goals."
        kids = [k for k in self.kids(up) if k is not node]
        place = len(kids) if where == "under" else kids.index(at) + (where == "after")
        before = [n for n in self.path() if n is not node]
        node["parent"] = up["id"]
        kids.insert(place, node)
        spots = sorted(n for n, x in enumerate(self.nodes) if x in kids)
        for n, k in zip(spots, kids):
            self.nodes[n] = k
        if self.walk:
            self.walk.moved(node)
        if not self.over and node in self.path():      # the work stands in it: the way to it is another one now
            for n in before:
                if n not in self.path() and n["state"] == OPEN:
                    n["state"] = WAITING
            self.go_to(self.here)
            self.news = f"The user moved the step you are at, it is step {self.number(self.here)} now. The work in it goes on."
        self.event(f"he moves a step {where} another one, it is {self.number(node)} now: {cut(node['what'], 80)}")
        return ""

    news = ""
    walk = None                                       # core/plan_walk.py: this job has a plan

    # ---------- the worker's tools ----------
    def tool(self, name: str, args: dict) -> str:
        self.nudges = 0
        args = args if isinstance(args, dict) else {}
        if name == "look_again":
            return self.look_again(args)
        if self.held():
            return f"error: {self.brief()}"
        if self.over or not self.here:
            return "error: there is no open job. Tell the user how it stands."
        node = self.here
        got = {"step_finished": self.finished, "add_steps": self.steps, "need_first": self.first}[name](args)
        return f"{got}\nThe other steps you named stay open too: name them again when this one is closed." if name == "step_finished" and args.get("also") and node["state"] in (WAITING, OPEN) else got

    def left_to_it(self) -> bool:
        """Did he say "you decide" in this job? The newest of his words about it count."""
        return any(LEFT.search(str(t).split("[you answered: ")[0]) for n in self.nodes for t in n["said"][-3:])

    def finished(self, args: dict) -> str:
        node, said = self.here, re.match(r"(?:step|number|no\b|\W)*(\d+(?:\.\d+)*)", word(args, "step").lower())
        mine, said = self.number(node), said[1] if said else ""
        if said != mine and not (mine == "0" and said == "1" and not self.kids(node)):      # no number is a wrong one too: of two calls at once the second would close a step it never saw
            return f"error: you are at step {mine}, {f'not {said}' if said else 'and step has to say so'}. {self.brief()}\nWhen THIS one is complete (also when you did it already): step_finished with step {mine}."
        result = cut(" ".join(word(args, "result").split()), RESULT)
        if not result:
            return "error: say in result what you found or made. Later steps see only this."
        node["looked_for"] = cut(word(args, "looked_for"), 200)
        found = word(args, "found").lower().replace("_", " ")
        found = NO if found in ("false", "not found") else found if found in (YES, NO, NEEDLESS) else YES
        if found == NO and node.get("asks"):          # it was a question: no is an answer
            found, result = YES, cut(result if re.match(r"\W*no", result, re.I) else f"No. {result}", RESULT)
        if (left := self.left_to_it()) and node.get("pick"):
            node["pick"] = False                      # asked again and again although he had said "you decide" (review of 12-28: refused eight times in one job)
            self.event("he left the choice to it")
        if found != NEEDLESS and not node["said"] and not left and WAITS.search(f"{node['looked_for']} {result}"):
            node["pick"], found = True, YES           # "waiting for your answer" and closed in one breath: the next steps went on without him; as "not found" the planner made the same question again, five times (12-26)
            self.event("it waits for his answer")
        if found == NO:
            return self.trouble(node, f"You say it can not be done: {result}", result)
        if found == YES and node.get("pick") and not node["said"]:
            return "error: the user picks here. Write him the options with your recommendation and ask which one, without calling a tool. Close the step when he has answered."
        if found == YES and node.get("makes") and not node.get("changed") and not node.get("told_empty"):
            node["told_empty"] = True                 # said once: what it calls done stands
            return "error: nothing was written in this step yet, and the change itself belongs to it: a plan or a look is not the change, and the next step runs it. Make it now. Is everything of it in the files already, from an earlier step: step_finished once more, and name the files."
        if found == YES and self.check:
            try:
                node["asked"] = "\n".join([node["what"], *node["said"], str(node.get("source") or ""), *(self.lists if node["parent"] is None else [])])      # his words, only for the check
                got = self.check(node)
            except Exception as exc:                  # a check that breaks says nothing about the work
                if type(exc).__name__ in ("NotRun", "Stopped"):
                    raise                             # he pressed Stop
                self.event(f"the check itself broke: {type(exc).__name__}: {cut(exc, 120)}")
                got = None
            finally:
                node.pop("asked", None)
            if got and not got[0]:
                return self.failed(node, got[1], str(got[2]), result)
            node["checked"] = got[1] if got else ""
            self.note_too = str(got[2] or "") if got else ""
        self.shut(node, SKIPPED if found == NEEDLESS else DONE, result)
        self.missed = 0 if found == YES else self.missed
        beside = stack_also.close(self, node, args.get("also"))
        if self.walk:
            self.walk.finished(node)
        return f"Noted: step {mine} is {'not needed' if found == NEEDLESS else 'finished'}.\n{beside}{self.also()}{self.move_on(node)}"

    def also(self) -> str:
        """What the check saw beside: said, never a reason to send back."""
        text, self.note_too = getattr(self, "note_too", ""), ""
        if text:
            self.event(f"NOTE: {cut(text, 300)}")
        return f"{text}\n" if text else ""

    def shut(self, node: dict, state: str, result: str) -> None:
        for k in self.kids(node):
            if k["state"] in (WAITING, OPEN):
                self.shut(k, SKIPPED, "its job was closed")
        node.update(state=state, result=result, found=state)
        up = self.get(node["parent"])
        if up:
            up["since"] = up["clears"]
            up["heard"] = [*up.get("heard", []), *node.get("heard", []), *node["said"]][-12:]      # what he said in the middle of a step goes up with it: a wish for a later step was gone when step 2 closed (12-25, 065718)
        self.event(f"CLOSED {self.number(node)} ({state}): {cut(result, 160)}")
        self.write(f"step-{node['id']}.md", self.whole(node))

    def move_on(self, node: dict) -> str:
        """The next one beside it, else those that were not done once more, else up."""
        up = self.get(node["parent"])
        if self.walk and up and (node.get("card") or node.get("part") or node["opened_by"] == "him" and up.get("card") in ("goal", "later") or up.get("planned")):
            return self.walk.after(node)
        if not up and self.other():
            self.go_to(self.open_under(self.other()))
            return f"That job is complete. Another one was left open, go on with it.\n{self.brief()}"
        if not up:
            self.over = True
            return "That was the whole job. Now tell the user in a few plain sentences what is there, and what is not done."
        if self.missed >= ROW:
            return self.halt(up)
        kids = self.kids(up)
        after = kids[kids.index(node) + 1:] + kids[:kids.index(node)]
        nxt = next((k for k in after if k["state"] in (WAITING, OPEN)), None)
        if nxt is None and node["opened_by"] == "steps":
            nxt = next((k for k in kids if k["state"] == MISSED and not k["again"]), None)
            if nxt:
                nxt.update(again=True, stuck=STUCK - 1, fails={})
        self.go_to(self.open_under(nxt or up))
        return self.brief() + ("" if nxt or up["parent"] else self.back_to_his_words(up))

    def back_to_his_words(self, top: dict) -> str:
        """All steps are done: once, what was asked stands there again, word for word. No check and no judge; the worker looks itself (idea from local-opencode-kit, found by the model's own research, 12-25)."""
        steps = [k for k in self.kids(top) if k["opened_by"] == "steps"]
        if not self.look_back or top.get("looked_back") or len(steps) < 3:
            return ""
        top["looked_back"] = True
        asked = "\n".join(dict.fromkeys(x for k in steps for x in str(k.get("source") or "").splitlines() if x))
        return ("\n\nBEFORE YOU CLOSE IT, look back once. This is what was asked, word for word:\n" + cut("\n".join([top["what"], *top["said"], asked]).strip(), int(self.window * .6)) +
                "\nGo through it line by line and compare it with what is there NOW: look at the places again, all of them in one or two calls, and where numbers come out, work out one of them by hand. "
                f"Mend what is not so; what is right stays as it is. Then step_finished with step {self.number(top)}.")

    def halt(self, up: dict) -> str:
        self.over = self.path(up)[0]["halted"] = True
        self.event(f"STOPPED: {ROW} jobs in a row could not be done")
        return (f"{ROW} steps in a row could not be done, so the work stops here: the later ones most likely need them.\n" + "\n".join(self.lines(up, 2000)) +
                "\nTell the user in a few plain sentences how far it came, what does not work, and what you would need.")

    def steps(self, args: dict) -> str:
        node, rows = self.here, args.get("steps")
        rows = [r if isinstance(r, dict) else {"what": r} for r in rows] if isinstance(rows, list) else []
        rows = [r for r in rows if len(str(r.get("what") or "").strip()) > 2]
        if len(rows) < 2:
            return f"error: one step is the job itself. Just do it. {self.brief()}"
        if len(rows) > MANY:
            return f"error: {len(rows)} steps are too many for one call, nothing was noted. Make at most {MANY} groups, each group is split when you are at it. {self.brief()}"
        have, plan = {self.flat(k["what"]) for k in self.kids(node)}, {self.flat(k["what"]) for n in self.path() for k in [n, *self.kids(n)]}
        fresh = [r for r in rows if self.flat(r["what"]) not in have]
        if not fresh or all(self.flat(r["what"]) in plan for r in rows):      # the same list once more would go down for ever
            return f"error: these steps are there already. {self.brief()}"
        if len(self.path()) > DEEP:
            return f"error: you are {DEEP} levels down, no further. {self.brief()}"
        seen = [x for n in self.path() for t in [n["what"], *n["said"]] for x in own_words.lines_of(t)] + self.lists
        made = [self.add(node["id"], r["what"], "steps", alone=r.get("alone") is True, source=own_words.source(r["what"], seen)) for r in fresh]
        self.event(f"STEPS under {self.number(node)}: {len(made)}")
        self.go_to(made[0])
        return f"Noted: {len(made)} steps{f' ({len(rows) - len(made)} of your list were there already)' if len(rows) > len(made) else ''}.\n{self.brief()}"

    def first(self, args: dict) -> str:
        node, what = self.here, word(args, "what")
        if len(what) < 3:
            return "error: say what must be done first."
        if any(self.flat(what) == self.flat(p["what"]) for p in self.path()):
            return f"error: that is what you are doing already. {self.brief()}"
        if len(self.path()) > DEEP:
            return f"error: you are {DEEP} levels down, no further. {self.brief()}"
        self.go_to(self.add(node["id"], what, "worker"))
        return f"Noted.\n{self.brief()}"

    def failed(self, node: dict, name: str, text: str, result: str) -> str:
        """The app's own check says no: that is a job of its own, under this one."""
        text = text.strip()
        key = re.sub(r"\d+(?:\.\d+)?s\b|0x[0-9a-f]+|line \d+", "", text)[-600:]
        node["fails"][key] = times = node["fails"].get(key, 0) + 1
        node["claimed"] = result
        self.event(f"CHECK of {self.number(node)} says no ({name}), {times}. time: {cut(text, 160)}")
        if times < SAME <= sum(node["fails"].values()) // SAME:
            return self.trouble(node, f"It fails again and again, each time in another way ({name}):\n{cut(text, 2500)}", result)
        if times >= SAME:
            return self.trouble(node, f"The same thing fails for the {times}. time ({name}):\n{cut(text, 2500)}", result)
        if node["opened_by"] == "check":              # it is there to mend this: stay, not one more level down
            return f"Step {self.number(node)} is not complete yet. The app looked ({name}) and this came:\n{cut(text, 4000)}\n\n{self.brief()}"
        said = next((ln.strip() for ln in reversed(text.splitlines()) if ln.strip()), name)
        self.go_to(self.add(node["id"], f"Mend this: {cut(said, 200)}", "check", command=name))
        return f"Step {self.number(node)} is not complete yet. The app looked ({name}) and this came:\n{cut(text, 4000)}\n\n{self.brief()}"

    def trouble(self, node: dict, why: str, result: str) -> str:
        node["stuck"] += 1
        asked = f"Noted: step {self.number(node)} does not work yet. The app asks an outside helper about it now, its advice comes next. You stay at this step."
        if self.walk and self.walk.last(node) and self.outside(node, why, result):      # before the plan gives it up
            return asked
        planned = self.walk.failed(node, why) if self.walk else ""
        if planned:
            return planned
        if node["stuck"] >= STUCK and self.outside(node, why, result):
            return asked
        self.event(f"STUCK at {self.number(node)}, {node['stuck']}. time: {cut(why, 120)}")
        if node["stuck"] >= STUCK:
            self.missed += node["opened_by"] != "check"      # mending one step three times is not three jobs
            self.shut(node, MISSED, result)
            return f"Noted: step {self.number(node)} is not done, the work goes on without it.\n{self.move_on(node)}"
        tried = "\n".join(self.lines(node, 2500))
        return (f"{why}\nYou are still at step {self.number(node)}: {cut(node['what'], 500)}\n" + (f"What was tried under it:\n{tried}\n" if tried else "") +
                "Choose one: another way than before (look it up on the web when you can); add_steps, to split it into smaller pieces; need_first, when something else is missing; or ask the user, by writing your question.")

    @staticmethod
    def flat(text) -> str:
        return re.sub(r"[\W_]+", " ", str(text).lower()).strip() or str(text)      # every alphabet, not only ours

    # ---------- when it stops ----------
    def stopped(self, text: str) -> str:
        """The worker wrote something and called no tool. "" = that is the answer for the user, else what it is told."""
        text = str(text or "")
        self.words, asked, self.asked = cut(text, 600), self.asked, False
        node = self.here
        if asked and node and node["said"] and text.strip() and "[you answered: " not in node["said"][-1]:      # shown again at the end, and answered a second time (12-25)
            node["said"][-1] += f" [you answered: {cut(' '.join(text.split()), 120)}]"
        if self.over or not node:
            return ""
        if (ends := SHALL.search(text)) and not re.search(r"\b(?:delet|remov|install|download|buy|pay|send|overwrit|replac|publish)", ends[0], re.I) and not self.held() and not node.get("pick") and node["parent"] and not node.get("shall"):
            node["shall"] = True                      # "want me to continue?" is no question: that is what the plan is for (12-26). Once for each step
            return f"{NOTE} Yes, go on, you need not ask for that. {self.brief()}"
        if not node["parent"] and not self.kids(node) and not node["log"] and not node["said"] and OFFER.search(text):      # "noted. anything else?" is the end, no question: left open, his next message fell into this job and was sent back twice (ev_said_before, 12-26)
            self.shut(node, DONE, cut(" ".join(text.split()), RESULT))
            self.over = not self.other()
            return "" if self.over else self.stopped("")
        if asks_him(text) or text.strip() and (self.held() or node.get("pick") and not node["said"]):
            self.event("it asks the user")
            return ""
        alone = not node["parent"] and not self.kids(node)
        if text.strip() and not alone and not node["parent"] and not asked and all(k["state"] not in (WAITING, OPEN) for k in self.kids(node)) and not self.other_than(node):
            self.shut(node, DONE, cut(" ".join(text.split()), RESULT) or "done")      # every step is closed and it tells him so: that is the end (12-24: it said so four times)
            self.over = True
            return ""
        if alone and not node["clears"] and asked and node["said"] and node["log"]:
            self.nudges += 1                          # he asked something in the middle of the work: that answer is not the end of it
            return f"{NOTE} {SHOWN} Go on with: \"{cut(node['what'], min(4000, int(self.window * .3)))}\"\nDo now what is still missing. Only when nothing of it is missing, answer in a few sentences."
        if alone and not node["clears"] and self.nudges == 1 and node["said"] and node["log"]:      # 12-25, 050131: "no, none of it is there yet" closed the whole job, and with it all its wishes were gone
            self.nudges += 1
            return f"{NOTE} Is something of what the user asked for still to do? Then do it now, with the tools. Is all of it done: step_finished with step 0."
        if alone and not node["clears"]:
            self.shut(node, DONE, cut(" ".join(text.split()), RESULT) or "answered")      # an ordinary message with an ordinary answer
            self.over = not self.other()
            if self.over:
                return ""
            self.nudges += 1
            self.go_to(self.open_under(self.other()))
            return f"{NOTE} {SHOWN} Another job was left open, go on with it.\n{self.brief()}"
        if REFUSES.search(text) and node["parent"]:
            if self.walk and not node.get("refused"):
                node["refused"] = True
                if self.walk.refused(node, text):
                    return f"{NOTE} You are right, the plan was changed. {self.brief()}"
            node["hold"] = True                       # it will not do it and the plan stands: he decides, nobody pushes on
            self.event("it says that this step was not asked for: the user decides")
            return ""
        self.nudges += 1
        if self.nudges > NUDGES:
            self.event(f"it stopped {NUDGES} times without a call: back to the user")
            return ""
        if alone:
            return f"{NOTE} Your chat was cleared on the way, so look once more at what the user asked for:\n\"{cut(node['what'], int(self.window * .3))}\"{self.his(node)}\nAll of it is there: step_finished with step 0. Something is left: go on with it."
        return f"{NOTE} {SHOWN + ' Go on. You asked him something: take the reading you think most likely and do not weigh it again. ' if asked else 'You stopped, but the work goes on. '}{self.brief()}"

    # ---------- what it is shown ----------
    def his(self, node: dict, most: int = 6000) -> str:
        said = node["said"][-30:]                     # many messages: each gets shorter, the place must fit
        return (f"\n[{len(node['said']) - 30} older messages of the user]" if len(node["said"]) > 30 else "") + "".join(
            f"\nThe user said here: \"{cut(s, max(60, min(1500, most // len(said))))}\"" for s in said)

    def after(self, node: dict) -> int:
        kids = self.kids(self.get(node["parent"])) if node["parent"] else []
        return sum(k["state"] in (WAITING, OPEN) and k is not node for k in kids)

    def brief(self, part: float = 1) -> str:
        """The place in a few lines: where, what, and what came out just before. part: smaller, when the window is small."""
        node, most = self.here, int(self.window * .3 * part)
        if not node:
            return ""
        if self.over:
            return "No step is open now. Tell the user in a few plain sentences how it stands."
        way, no = self.path(node), self.number(node)
        out = ["YOU ARE HERE: " + " > ".join(f"{self.number(n)} {cut(n['what'], 70)}" for n in way[:-1]) + (" > " if len(way) > 1 else "") + f"step {no}"]
        kids = self.kids(node)
        if self.held():
            return "\n".join([*out, f"Step {no}: {cut(node['what'], min(4000, most))}", "THIS STEP IS RED: the user wants to look before it begins. Call no tool. Write him in a few plain lines what came out so far and what you would do in this step, " + (f"and that it goes on by itself when {self.until()}." if self.until() else "and that he says \"go on\".")])
        if kids:
            out.append(f"You are back at step {no}: {cut(node['what'], min(1500, most))}{self.his(node, min(6000, most))}\nWhat came out below it:\n" + "\n".join(self.lines(node, min(3000, most))))
            if node.get("heard"):                     # only here, at the end: the steps after it do not carry his old words along
                out.append("While you worked at the steps the user also said (is each of it done or answered?):\n" + "\n".join(f"- \"{cut(s, 400)}\"" for s in node["heard"]))
            if node["words"]:
                out.append(f"Before that you said: \"{cut(node['words'], 300)}\"")
            out.append(f"Something of step {no} is left: do it. It is complete: step_finished with step {no}, and one result for all of it.")
        else:
            from_ = node.get("source") or (self.get(node["parent"]).get("source") if node.get("part") else "")
            told = (f"\nThe list it comes from says, word for word (this counts):\n{cut(from_, most)}" if not node.get("card") and not node.get("part") else
                    f"\nWhat was asked, word for word (it counts more than the lines above; what the user said later counts most):\n{cut(from_, most)}") if from_ else ""
            out.append(f"Step {no}: {cut(node['what'], min(4000, most))}{told}{self.his(node, min(6000, most))}")
            left = self.after(node)
            out.append((f"{left} more steps come after it, the app gives them to you one by one. " if left else "") + f"Do only this one, then step_finished with step {no}.{step_before.told(self, node)}")
        return "\n".join(out) + self.own(node, most)

    def own(self, node: dict, most: int) -> str:
        how = part = ""
        for up in self.path(node):                    # the highest one that has instructions gives them; else every step of a research writes a report of its own (12-25: three)
            how = str(self.how(up) or "").strip()
            if how:
                part = "" if up is node else "\nThis step is only a part of it: its notes go into the same file. The one report is written at the very end, not in this step."
                break
        how = f"{cut(how, min(4000, most))}{part}" if how else ""
        return f"\n{how}" if how else ""

    def line(self, node: dict, most: int) -> str:
        sign = {DONE: "", MISSED: "NOT DONE: ", SKIPPED: "not needed: "}.get(node["state"], "")
        return f"{self.number(node)} {cut(node['what'], 110)} -> {sign}{cut(node['result'], most)}"

    def lines(self, top: dict, room: int, extra: int = 0) -> list[str]:
        """What is closed under a job, nested. When it does not fit: the deepest of it goes first, then results become short, then old ones are only counted (his word, 12-24 19:32)."""
        rows = []

        def walk(node, deep):
            for k in self.kids(node):
                if k["state"] in (DONE, MISSED, SKIPPED):
                    rows.append([deep, k])
                    walk(k, deep + 1)
        walk(top, 0)
        texts = {k["id"]: "  " * d + self.line(k, 420) for d, k in rows}
        total = lambda: sum(len(texts[k["id"]]) + 1 for _, k in rows)
        for deep in range(max((d for d, _ in rows), default=0), 0, -1):
            while total() > room and any(d == deep for d, _ in rows):
                rows.remove(next(r for r in rows if r[0] == deep))      # the oldest of the deepest
        for d, k in rows:
            if total() <= room:
                break
            texts[k["id"]] = "  " * d + self.line(k, 60)
        gone = []
        while total() > room and len(rows) > 3:
            gone.append(rows.pop(0)[1])
        return ([f"{self.number(gone[0])} to {self.number(gone[-1])}: closed before (look_again with step shows one)"] if gone else []) + [texts[k["id"]] for _, k in rows]

    def block(self, part: float = 1) -> str:
        """The whole place, for the beginning of a chat that was cleared."""
        node, room, most = self.here, int(self.window * HISTORY * 3 * part), int(self.window * .3 * part)
        if not node:
            return ""
        way = self.path(node)
        old = [n for n in self.kids(None) if n is not way[0]]
        out = [f"{NOTE} Your chat was cleared because it was full. This is where you are; nothing else is needed from before."]
        if old:
            out.append("Earlier in this chat:\n" + "\n".join(f"- {cut(n['what'], 200)} -> {cut(n['result'], 200)}" for n in old[-8:]))
        out.append(f"What the user wants:\n\"{cut(way[0]['what'], most)}\"{self.his(way[0], min(6000, most)) if len(way) > 1 else ''}")
        for n in way[:-1]:                            # higher levels and the branch it is in: each gets its share, what one does not need the next may have
            share = max(int(600 * part), room // (way.index(node) - way.index(n) + 1))
            got = self.lines(n, share)
            room -= sum(map(len, got))
            if n is not way[0]:
                out.append(f"Under it, step {self.number(n)}: {cut(n['what'], max(90, min(600, most // len(way))))}{self.his(n, min(6000, most // len(way)))}")
            if got:
                out.append(f"Closed under step {self.number(n)}:\n" + "\n".join(got))
        out.append(self.brief(part) if self.over or len(way) > 1 or self.kids(node) else f"You are at the whole job (step 0).{self.his(node, min(6000, most))}{self.own(node, most)}")
        did = self.did(node, int(self.window * LOG * 3 * part))
        if did:
            out.append(f"What you did at this step so far, oldest first (look_again with the call shows an answer whole):\n{did}")
        if self.words:
            out.append(f"Your last words were: \"{self.words}\"")
        return "\n\n".join(out)

    def did(self, node: dict, room: int) -> str:
        """Too much of it: what was only looked at goes first, the oldest first; what was found out, changed and run stays longest."""
        rows, total = list(node["log"]), sum(len(t) + 1 for t in node["log"])
        for t in [t for t in rows if re.match(r"call \d+: (?:looked|listed|searched)", t)]:
            if total <= room:
                break
            rows.remove(t)
            total -= len(t) + 1
        out = []
        for text in reversed(rows):
            text = text if room > 1500 else cut(re.sub(r"\s+", " ", text), 160)
            room -= len(text) + 1
            if room < 0:
                out.append("[older ones left out]")
                break
            out.append(text)
        return "\n".join(reversed(out))

    # ---------- what was done ----------
    def note(self, call: dict, got: str, root: str = "") -> None:
        """Every other tool call, written down by the app at the place where it happened."""
        self.nudges, before = 0, len(self.rec.rows)
        if call.get("name") == "read_file":
            self.lists = list(dict.fromkeys([*self.lists, *own_words.lines_of(got)]))[-400:]
        self.rec.note(call, got, root)
        self.made = step_before.note(self.made, call, got, root, self.rec.calls, self.at)
        if self.here:
            self.here["log"] += [cut(r, 900) for r in self.rec.rows[before:]]
            self.here["log"] = self.here["log"][-400:]
            self.here["quiet"] = 0 if call.get("name") in ("edit_file", "write_file", "delete", "change_where") else self.here.get("quiet", 0) + 1
            if self.here["quiet"] == 0 and not str(got).startswith("error"):
                for up in self.path(self.here):       # a step that has to make something: was anything written in it?
                    up["changed"] = True
        self.write(f"call-{self.rec.calls}.txt", self.rec.kept.get(self.rec.calls, got))
        if self.keep:
            self.rec.kept.clear()
        del self.rec.rows[:-50]

    def speak(self, text: str) -> None:
        """What the worker says beside its calls is what it has FOUND OUT, so it stands in the log, word for word. Without it the same missing price was found six times, after each clearing anew (12-24, 200922)."""
        text = " ".join(str(text or "").split())
        if text:
            self.words = cut(text, 600)
            line = f"you said: {cut(text, 500)}"
            if self.here and not self.over and line not in self.here["log"][-12:]:      # several calls in one turn: once
                self.here["log"].append(line)

    def tag(self, name: str) -> str:
        """Behind the answer of what changes or runs something: where it is. In the first real run the worker had step 1 done and went on with step 2 without a word (12-24)."""
        node = self.here
        small = node and not node["parent"] and not any(n["parent"] == node["id"] for n in self.nodes)
        if small and (n := node.get("quiet", 0) - SMALL_LOOK) >= 0 and n % AGAIN == 0:
            return LOOKED.format(node["quiet"])
        if not node or name not in ("edit_file", "write_file", "delete", "run"):
            return ""
        if not node["parent"]:                                            # a small job without steps
            node["used"] = node.get("used", 0) + 1
            return CIRCLING.format(node["used"]) if small and node["used"] % LONG_JOB == 0 else ""
        quiet, node["used"] = node.get("quiet", 0), node.get("used", 0) + 1
        if self.walk and node["used"] % LONG_STEP == 0:                   # 12-25, fake_again: the step was done after 16 calls, then 90 more went into understanding every detail
            return (f"\n[{node['used']} commands and changes at step {self.number(node)}, that is a lot for one step. It is complete when: {cut(node.get('done_when') or node['what'], 200)}. Is that there? step_finished now, do not go deeper. "
                    "Is it not there: step_finished with found no, and say what stands in the way; then the plan is changed.]")
        if quiet and quiet % LONG_LOOK == 0:                              # 12-25, 031645: 170 harmless calls in the first of five steps, until the time was over
            return (f"\n[{quiet} calls in a row at step {self.number(node)} ({cut(node['what'], 70)}) and nothing was written. You know enough for this step: call step_finished now with what you found out, "
                    "what is still unclear goes into the result. Only when it can not be closed: add_steps, or need_first.]")
        return f"\n[You are at step {self.number(node)}. Complete? Then step_finished first.]"

    def write(self, name: str, text: str) -> None:
        if self.keep:
            try:
                self.keep.mkdir(parents=True, exist_ok=True)
                (self.keep / name).write_text(str(text), encoding="utf-8", errors="replace")
            except OSError:
                pass

    def whole(self, node: dict) -> str:
        return f"Step {self.number(node)}: {node['what']}\nState: {node['state']}\nLooked for: {node['looked_for'] or '-'}\nResult: {node['result']}\n\n" + "\n".join(self.lines(node, 8000)) + "\n\nWhat was done:\n" + "\n".join(node["log"])

    def look_again(self, args: dict) -> str:
        n, step, way = args.get("call"), word(args, "step"), self.path()
        if step:
            node = next((x for x in self.nodes if self.number(x) == step and self.path(x)[0] is way[0]), None)      # numbers begin anew in every whole job
            return cut(self.whole(node), int(self.window * .6)) if node else f"error: there is no step {step}"
        if type(n) is not int:
            return "error: say which call, as a number, or which step"
        got = self.rec.kept.get(n)
        if got is None and self.keep and (self.keep / f"call-{n}.txt").is_file():
            got = (self.keep / f"call-{n}.txt").read_text(encoding="utf-8")
        return cut(got, int(self.window * .6)) if got is not None else f"error: there is no call {n}"

    # ---------- the chat ----------
    def fit(self, messages: list, extra: int = 0) -> list:
        """The chat to be sent. Full: the oldest turns go, the place stands at the beginning. Only his fullness counts, never whether something is done."""
        if self.news:
            messages, self.news = [*messages, {"role": "user", "content": f"{NOTE} {self.news}\n{self.brief()}"}], ""
        if size(messages) + extra <= self.window * self.start or not self.nodes:
            return messages
        node, before = self.here, size(messages) + extra
        head = [m for m in messages[:1] if m.get("role") == "system"]
        body, turns = messages[len(head):], []
        for m in body:                                # a turn: what the worker says, with the answers to its calls; or one message to it
            if m.get("role") == "tool" and turns:
                turns[-1].append(m)
            else:
                turns.append([m])
        if node:
            node["clears"] += 1
            if node["clears"] - node["since"] >= 2 and not node["told_big"]:
                node["told_big"] = True
                self.event(f"TOO BIG: {self.number(node)} filled the chat twice")
                big = (f"\n\nThis step has filled your chat twice, so it is too big for one go. Split it now with add_steps: 2 to 7 pieces, each with what is there afterwards. What is done already is no piece." +
                       " When you do not know how it is done, look on the web first.")
            else:
                big = ""
        else:
            big = ""
        self.clears += 1
        for part in (1, .5, .25, .1):                 # a small window, a long path: the place gets shorter until the newest turn has room beside it
            block = {"role": "user", "content": self.block(part) + big}
            if size([*head, block]) + extra <= self.window * (self.start - .15):
                break
        room, stay = self.window * self.down - size([*head, block]) - extra, []
        for t in reversed(turns):
            if t[0].get("role") == "user" and str(t[0].get("content") or "").startswith(NOTE) and "Your chat was cleared because" in str(t[0]["content"])[:80]:
                break                                 # the place as it was at the last clearing: old
            if stay and size(t) > room:
                break
            if not stay and size(t) > max(room, self.window * .1):
                t = self.shorter(t, int(max(room, self.window * .1)))      # one giant turn: shortened, it must not stay away
            stay.insert(0, t)
            room -= size(t)
        out = [*head, block, *(m for t in stay for m in t)]
        self.event(f"CLEARED the chat: {before} -> {size(out) + extra} tokens, at {self.number(node) if node else '-'}")
        return out

    @staticmethod
    def shorter(turn: list, most: int) -> list:
        """One turn in so many tokens: answers, thoughts and what was written into a call (a whole file). Every call stays, with arguments that can be read."""
        def args(text, each):
            if len(text) <= each:
                return text
            try:
                got = json.dumps({k: cut(v if isinstance(v, str) else json.dumps(v), each) for k, v in json.loads(text).items()}, ensure_ascii=False)
            except (ValueError, AttributeError):
                got = ""
            return got if 0 < len(got) <= each * 4 else json.dumps({"cut": cut(text, each)}, ensure_ascii=False)
        each, out = most * 3 // len(turn), turn
        while size(out) > most and each >= 30:
            out = [{**m, **{k: cut(m[k], each) for k in ("content", "reasoning_content") if isinstance(m.get(k), str)},
                    **({"tool_calls": [{**c, "function": {**c["function"], "arguments": args(c["function"]["arguments"], each)}} for c in m["tool_calls"]]} if m.get("tool_calls") else {})} for m in turn]
            each = each * 2 // 3
        return out

    def full(self, messages: list, extra: int = 0) -> bool:
        return size(messages) + extra > self.window * .8

    # ---------- kept ----------
    def state(self) -> dict:
        return {k: getattr(self, k) for k in ("nodes", "at", "clears", "nudges", "asked", "over", "missed", "words", "news", "lists", "made")} | {"events": self.events[-300:], "calls": self.rec.calls}

    def back(self, d: dict) -> None:
        for k in ("nodes", "at", "clears", "nudges", "asked", "over", "missed", "words", "news", "events", "lists", "made"):
            if k in d:
                setattr(self, k, d[k])
        self.rec.calls = int(d.get("calls") or 0)
