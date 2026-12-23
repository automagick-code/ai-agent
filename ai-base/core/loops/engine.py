"""A loop as a table, and the walker. Every step names each way it can end and where that leads; a step may run a fixed number of times, and has a place to go when that
is used up. So a loop can not hang, can not fall out in the middle, and always ends with a result, even when that is "not found, because ...".

The model never chooses the next step. It answers one small question per model step; what that means for the way is in the table.
check() proves a table before it is used, tests/test_loops.py throws garbage at it, and the page "Workflows" draws the same table: the picture is the code."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

END = "end"


class Stopped(Exception):
    """The user pressed Stop. What was found is kept."""


@dataclass(frozen=True)
class Step:
    who: str                                          # "app" or "model"
    does: str                                         # one plain sentence, shown to the user
    run: Callable                                     # run(state) -> (outcome, note)
    ways: dict                                        # outcome -> next step
    most: int                                         # how often it may run (per item when each is set)
    over: str                                         # where to go when that is used up, and when the step breaks
    each: bool = False                                # counted anew for every item (question, part)
    says: dict = field(default_factory=dict)          # outcome -> plain words for the page
    uses: str = ""                                    # the tool or the part of the app that runs underneath, for the page


@dataclass(frozen=True)
class Loop:
    name: str
    title: str
    about: str
    start: str
    last: str                                         # the step that closes the loop; also where it goes when the time is up
    items: int                                        # most items an "each" step can be counted for
    steps: dict


def check(loop: Loop) -> list[str]:
    """What is wrong with a table: a way that leads nowhere, a step nobody reaches, a step that can not get to the end, a limit without a way out."""
    bad, steps = [], loop.steps
    for name in (loop.start, loop.last):
        if name not in steps:
            bad.append(f"there is no step {name}")
    for name, s in steps.items():
        if s.who not in ("app", "model"):
            bad.append(f"{name}: who does it?")
        if s.most < 1:
            bad.append(f"{name}: may never run")
        if not s.ways:
            bad.append(f"{name}: has no way to end")
        for outcome, to in [*s.ways.items(), ("limit", s.over)]:
            if to != END and to not in steps:
                bad.append(f"{name}: \"{outcome}\" leads to {to}, which is not there")
    if bad:
        return bad
    reached, todo = set(), [loop.start, loop.last]
    while todo:
        name = todo.pop()
        if name != END and name not in reached:
            reached.add(name)
            todo += [*steps[name].ways.values(), steps[name].over]
    bad += [f"{n}: no step leads to it" for n in steps if n not in reached]
    for name in steps:                                # following only the ways out must reach the end, or a used-up limit could go round for ever
        at, seen = name, set()
        while at != END and at not in seen:
            seen.add(at)
            at = steps[at].over
        if at != END:
            bad.append(f"{name}: its ways out go round in a circle")
    if END in [w for n, s in steps.items() if n != loop.last for w in [*s.ways.values(), s.over]]:
        bad.append("only the last step may end the loop")
    return bad


def longest(loop: Loop) -> int:
    """The most steps a run can ever take."""
    return sum(s.most * (loop.items if s.each else 1) for s in loop.steps.values())


def fit(answer, shape: dict):
    """The answer in exactly the asked form: wrong kinds go, too long lists are cut. So no step has to doubt what it gets. None = nothing usable."""
    kind = shape.get("type")
    if "enum" in shape:
        return answer if answer in shape["enum"] else None
    if kind == "object":
        if not isinstance(answer, dict):
            return None
        got = {k: v for k, spec in shape["properties"].items() if (v := fit(answer.get(k), spec)) is not None}
        return got or None
    if kind == "array":
        return [v for x in answer if (v := fit(x, shape["items"])) is not None][:shape.get("maxItems", 100)] if isinstance(answer, list) else None
    if kind == "integer":
        return answer if isinstance(answer, int) and not isinstance(answer, bool) else None
    return " ".join(answer.split())[:4000] if isinstance(answer, str) else None


class State:
    """What one run knows. d is plain data and saved after every step, so a run goes on where it was."""

    def __init__(self, d: dict, ask=None, minutes: float = 30, stopped=lambda: False, say=lambda text: None) -> None:
        self.d, self._ask, self.minutes, self.stopped, self.say = d, ask, minutes, stopped, say
        for key, empty in (("visits", {}), ("trace", []), ("seconds", 0.0), ("silent", 0)):
            d.setdefault(key, empty)
        self.asked: list = []                         # what the model was asked in this step, and what it said: for the page

    def item(self) -> str:
        return "0"

    def ask(self, question: str, shape: dict, system: str, think: bool = False) -> dict:
        """One question. No usable answer: once more, then {} and the loop goes its way without."""
        for words in (question, question + "\n- Keep it short: only the most important."):
            if self.stopped():
                raise Stopped()
            try:
                got = self._ask(words, shape, system, think)
            except Stopped:
                raise
            except Exception as exc:                  # too long, cut off, no JSON
                self.asked.append({"question": words, "answer": f"(no answer: {exc})"})
                continue
            self.asked.append({"question": words, "answer": got})
            got = fit(got, shape)
            if got:
                self.d["silent"] = 0
                return got
        self.d["silent"] += 1
        return {}


def run(loop: Loop, s: State, save=lambda d: None) -> dict:
    """Walks to the end. Returns s.d."""
    d = s.d
    at = d.get("at") or loop.start
    begun, before, limit = time.monotonic(), d["seconds"], longest(loop) + len(loop.steps) + 5
    while at != END:
        d["seconds"] = round(before + time.monotonic() - begun, 1)
        if s.stopped():
            save(d)
            raise Stopped()
        if at != loop.last and (d["seconds"] > s.minutes * 60 or d["silent"] >= 4 or len(d["trace"]) > limit):
            d["cut"] = "the model did not answer" if d["silent"] >= 4 else f"the time limit of {s.minutes:g} minutes was reached" if d["seconds"] > s.minutes * 60 else "too many steps"
            at = d["at"] = loop.last
            continue
        step, key = loop.steps[at], f"{at}#{s.item()}" if loop.steps[at].each else at
        if d["visits"].get(key, 0) >= step.most:
            d["trace"].append({"step": at, "item": s.item(), "out": "limit", "to": step.over, "note": f"already {step.most} times", "s": 0})
            at = d["at"] = step.over
            continue
        d["visits"][key] = d["visits"].get(key, 0) + 1
        s.asked, t0, item = [], time.monotonic(), s.item()
        try:
            outcome, note = step.run(s)
        except Stopped:
            save(d)
            raise
        except Exception as exc:                      # a fault in a step is a way like any other: it is written down and the loop goes on
            outcome, note = "broke", f"{type(exc).__name__}: {exc}"
        to = step.ways.get(outcome, step.over)
        d["trace"].append({"step": at, "item": item, "out": outcome, "to": to, "note": str(note)[:300], "s": round(time.monotonic() - t0, 1), **({"asked": s.asked} if s.asked else {})})
        at = d["at"] = to
        save(d)
    d["at"] = ""
    d["seconds"] = round(before + time.monotonic() - begun, 1)
    save(d)
    return d


def table(loop: Loop) -> dict:
    """For the page: the same table as plain data."""
    return {"name": loop.name, "title": loop.title, "about": loop.about, "start": loop.start, "last": loop.last, "longest": longest(loop),
            "steps": [{"name": n, "who": s.who, "does": s.does, "uses": s.uses, "most": s.most, "each": s.each, "over": s.over, "ways": [{"out": o, "says": s.says.get(o, o), "to": t} for o, t in s.ways.items()]} for n, s in loop.steps.items()]}
