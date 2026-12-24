"""The walker of the language. A piece is a table of steps (core/loops/engine.py); here a step may also be another piece. Every piece ends in exactly one of five outcomes,
and whoever calls a piece must have a line for all five: check() refuses a table where one is missing. So a forgotten failure is found by the test, not by the user.

    done        result, proof                     need        what is in the way (kind, what)
    partly      what is done, open, why           other       the job is a different one: believed, so
                                                  impossible  why, tried

The model never chooses the next step. Everything a job knows is plain data, saved after every step: a job that was killed goes on where it was."""
from __future__ import annotations

import copy
import hashlib
import importlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..loops import engine as old
from ..loops.engine import END, Loop, Stopped

OUTCOMES = {"done": "done", "partly": "only a part of it", "need": "something is in the way", "other": "the job is a different one", "impossible": "it can not be done"}
NEEDS = ("know", "missing", "broken", "choice", "user")
DEEPEST = 16                                          # pieces inside pieces; a table that calls itself ends here
HERE = Path(__file__).resolve().parent


class Waiting(Exception):
    """Only the user can say how it goes on. The job is saved at this very step and goes on there with his answer."""

    def __init__(self, key: str, question: str, choices=(), why: str = "") -> None:
        super().__init__(question)
        self.key, self.question, self.choices, self.why = key, question, list(choices), why


@dataclass(frozen=True)
class Step(old.Step):
    piece: str = ""                                   # this step is another piece ...
    give: Callable | None = None                      # ... give(state) -> what it gets
    take: Callable | None = None                      # take(state, out): what is done with what it brought


def app(does: str, run: Callable, ways: dict, most: int, over: str, each: bool = False, uses: str = "") -> Step:
    return Step("app", does, run, ways, most, over, each, uses=uses)


def model(does: str, run: Callable, ways: dict, most: int, over: str, each: bool = False) -> Step:
    return Step("model", does, run, ways, most, over, each, uses="One question to the model, answer in a fixed form")


def call(does: str, piece: str, give: Callable, ways: dict, most: int, over: str, take: Callable | None = None, each: bool = False) -> Step:
    return Step("piece", does, lambda s: ("", ""), ways, most, over, each, piece=piece, give=give, take=take)


# ---------- the versions of a piece ----------
def versions(name: str) -> list[str]:
    return sorted(p.stem for p in (HERE / "pieces" / name).glob("v*.py"))


def active() -> dict:
    try:
        return json.loads((HERE / "active.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load(name: str, use: dict | None = None):
    """The module of a piece: NAME, WHAT, WHY, table()."""
    name, _, fixed = name.partition("@")              # "use_tool@v2": this table needs exactly that version
    version = fixed or (use or {}).get(name) or active().get(name) or "v1"
    if version not in versions(name):
        raise ValueError(f"there is no version {version} of the piece {name}")
    return importlib.import_module(f"{__package__}.pieces.{name}.{version}")


def every() -> list[str]:
    return sorted(p.name for p in (HERE / "pieces").iterdir() if versions(p.name))


def check(loop: Loop, known=None) -> list[str]:
    """What the old check finds, and: a piece that is not there, an outcome nobody thought of."""
    plain = {n: old.Step("app" if s.who == "piece" else s.who, s.does, s.run, s.ways, s.most, s.over) for n, s in loop.steps.items()}
    bad, known = old.check(Loop(loop.name, loop.title, loop.about, loop.start, loop.last, loop.items, plain)), every() if known is None else known
    for name, s in loop.steps.items():
        if s.who != "piece":
            continue
        if s.piece.partition("@")[0] not in known:
            bad.append(f"{name}: there is no piece {s.piece}")
        bad += [f"{name}: nobody says what happens when {s.piece} ends with \"{o}\"" for o in OUTCOMES if o not in s.ways]
        bad += [f"{name}: a piece can not end with \"{o}\"" for o in s.ways if o not in OUTCOMES]
    return bad


# ---------- a job ----------
class Job:
    """What all pieces of one job share: the tray, the tools, the model, the user, the limits."""

    def __init__(self, d: dict | None = None, *, ask=None, box=None, path: Path | None = None, use: dict | None = None, user=None, root=None, minutes: float = 60,
                 stopped=lambda: False, say=lambda text: None, sleep=time.sleep, sources=None, on_step=lambda path, does: None, base=None, opt=None) -> None:
        self.path = Path(path) if path else None
        self.d = d if d is not None else self._read() or {}
        for key, empty in (("wish", ""), ("rules", []), ("tray", {}), ("answers", {}), ("detours", []), ("root", {}), ("seconds", 0.0), ("silent", 0), ("state", "running")):
            self.d.setdefault(key, empty)
        for key in ("facts", "decisions", "open", "tried", "did", "notes"):
            self.d["tray"].setdefault(key, [])
        self.asker, self.box, self.use, self.user, self.minutes = ask, box, {**self.d.get("use", {}), **(use or {})}, user, minutes
        self.d["use"] = self.use
        self.root = Path(root) if root else None
        self.stopped, self.say, self.sleep, self.sources, self.on_step, self.base, self.opt = stopped, say, sleep, sources or {}, on_step, base, opt
        if box is not None and self.path and hasattr(box, "place"):
            box.place = self.path.parent / "scripts"
        self.begun, self.before = time.monotonic(), self.d["seconds"]

    def _read(self) -> dict | None:
        try:
            return json.loads(self.path.read_text(encoding="utf-8")) if self.path else None
        except (OSError, ValueError):
            return None

    @property
    def tray(self) -> dict:
        return self.d["tray"]

    def spent(self) -> float:
        return self.before + time.monotonic() - self.begun

    def late(self) -> bool:
        return self.spent() > self.minutes * 60

    def save(self) -> None:
        self.d["seconds"] = round(self.spent(), 1)
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        for n in range(6):                            # Windows: somebody may be reading it just now
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                time.sleep(0.05 * (n + 1))

    def rest(self, seconds: float) -> None:
        """Waits, but Stop is heard."""
        left = float(seconds)
        while left > 0:
            if self.stopped():
                raise Stopped()
            self.sleep(min(left, 1))
            left -= 1


class State:
    """What one run of one piece knows. d is plain data."""

    def __init__(self, job: Job, d: dict, path: str) -> None:
        self.job, self.d, self.path, self.asked = job, d, path, []
        for key, empty in (("args", {}), ("visits", {}), ("trace", []), ("subs", {}), ("i", 0)):
            d.setdefault(key, empty)

    @property
    def args(self) -> dict:
        return self.d["args"]

    @property
    def tray(self) -> dict:
        return self.job.tray

    def item(self) -> str:
        return str(self.d["i"])

    def end(self, kind: str, /, **carries) -> tuple[str, str]:
        """How this piece ends. The last step may still change it."""
        assert kind in OUTCOMES
        self.d["out"] = {"is": kind, **carries}
        return kind, str(carries.get("why") or carries.get("result") or carries.get("what") or "")[:200]

    def need(self, kind: str, what: str, /, **more) -> tuple[str, str]:
        assert kind in NEEDS
        return self.end("need", kind=kind, what=" ".join(str(what).split())[:400], **more)

    @property
    def out(self) -> dict:
        return self.d.get("out") or {}

    def ask(self, question, shape: dict, system: str = "", think: bool = False, ok=None, tokens: int = 0) -> dict:
        from . import ask
        return ask.ask(self, question, shape, system, think, ok, tokens)

    def ask_user(self, question: str, choices=(), why: str = "", exact: str = "") -> str:
        """His answer. Not there yet: the job stops here (Waiting) and goes on at this step with it. The same question is never put twice.
        exact: what the question is about, whole, when he sees only a part of it: his yes to one long command is no yes to another that begins the same."""
        key = self.key(question, exact)
        said = self.job.d["answers"].get(key)
        if said is None and self.job.user:
            said = self.job.user(question, list(choices))
            if said is not None:
                self.job.d["answers"][key] = str(said)
        if said is None:
            raise Waiting(key, question, choices, why)
        return str(said)


    @staticmethod
    def key(question: str, exact: str = "") -> str:
        return hashlib.sha1((question + (f"\0{exact}" if exact else "")).encode("utf-8", "replace")).hexdigest()[:12]

    def forget(self, question: str, exact: str = "") -> None:
        """His answer was meant for once: the next time he is asked again."""
        self.job.d["answers"].pop(self.key(question, exact), None)


def walk(job: Job, name: str, args: dict, d: dict, path: str = "") -> dict:
    """One piece, from where it stands to its end. Returns its outcome."""
    if "out" in d and d.get("at") == "":
        return d["out"]
    path = f"{path}/{name}" if path else name
    if path.count("/") >= DEEPEST:
        d["out"], d["at"] = {"is": "impossible", "why": "it goes too deep: one thing keeps needing another"}, ""
        return d["out"]
    if not d.get("args"):
        d["args"] = args
    loop = load(name, job.use).table()
    d["piece"], s = name.partition("@")[0], State(job, d, path)
    at, limit = d.get("at") or loop.start, old.longest(loop) + len(loop.steps) + 5
    while at != END:
        if job.stopped():
            job.save()
            raise Stopped()
        if at != loop.last and (job.late() or job.d["silent"] >= 5 or len(d["trace"]) > limit) and not d.get("calling"):
            d["cut"] = "the model does not answer" if job.d["silent"] >= 5 else f"the time limit of {job.minutes:g} minutes is over" if job.late() else "too many steps"
            at = d["at"] = loop.last
            continue
        step = loop.steps[at]
        key = f"{at}#{s.item()}" if step.each else at
        going_on = d.get("calling") == at
        if not going_on:
            if d["visits"].get(key, 0) >= step.most:
                d["trace"].append({"step": at, "item": s.item(), "out": "limit", "to": step.over, "note": f"already {step.most} times", "s": 0})
                at = d["at"] = step.over
                continue
            d["visits"][key] = d["visits"].get(key, 0) + 1
        s.asked, t0, item = [], time.monotonic(), s.item()
        before = None if step.who == "piece" else copy.deepcopy({k: v for k, v in d.items() if k not in ("subs", "trace")})
        d["at"] = at
        job.on_step(path, step.does)
        try:
            if step.who == "piece":
                number = f"{key}.{d['visits'][key]}"
                if not going_on:
                    d["subs"][number] = {"args": step.give(s)}
                    d["calling"] = at
                    job.save()
                out = walk(job, step.piece, d["subs"][number]["args"], d["subs"][number], path)
                if step.take:
                    step.take(s, out)
                d.pop("calling", None)
                outcome, note = out["is"], str(out.get("why") or out.get("what") or out.get("result") or "")
            else:
                outcome, note = step.run(s)
        except Waiting:
            _as_before(d, before, key)                # it was not used up: the same step again, from its start, with the answer
            job.save()
            raise
        except Stopped:
            _as_before(d, before, key)                # 12-24: stopped in the middle of a step that may run once: going on, it was left out
            job.save()
            raise
        except Exception as exc:                      # a fault in a step is a way like any other
            d.pop("calling", None)
            outcome, note = "broke", f"{type(exc).__name__}: {exc}"
        to = step.ways.get(outcome, step.over)
        d["trace"].append({"step": at, "item": item, "out": outcome, "to": to, "note": str(note)[:300], "s": round(time.monotonic() - t0, 1), **({"asked": s.asked} if s.asked else {})})
        at = d["at"] = to
        job.save()
    if not (d.get("out") or {}).get("is") in OUTCOMES:
        d["out"] = {"is": "impossible", "why": d.get("cut") or next((t["note"] for t in reversed(d["trace"]) if t["out"] == "broke"), "") or "it ended without a result"}
    d["at"] = ""
    job.save()
    return d["out"]


def _as_before(d: dict, before: dict | None, key: str) -> None:
    """A step that was broken off begins again: what it had taken out of its notes or counted up is as before. What it wrote down new stays (way_out: "counted")."""
    if before is not None:
        d.update(before)
        d["visits"][key] -= 1


def run(job: Job, name: str, args: dict) -> dict:
    """A whole job: its outcome, or {"is": "waiting", question, choices, key} when only the user can say how it goes on (answer() and run() again)."""
    job.d["state"] = "running"
    job.d.pop("waiting", None)
    if job.box is not None and hasattr(job.box, "cards"):
        from . import finders
        finders.ready(job)                            # 12-24: a job killed in the middle of a count went on without its tools, and noted "this did not work"
    job.d["silent"] = 0                               # going on later: the model that was gone may be there again
    try:
        out = walk(job, name, args, job.d["root"])
    except Waiting as w:
        job.d["state"], job.d["waiting"] = "waiting", {"key": w.key, "question": w.question, "choices": w.choices, "why": w.why}
        job.save()
        return {"is": "waiting", **job.d["waiting"]}
    except Stopped:
        job.d["state"] = "stopped"
        job.save()
        raise
    job.d["state"] = out["is"]
    job.save()
    return out


def answer(job: Job, text: str) -> None:
    """What the user said to the question the job waits with."""
    waits = job.d.get("waiting")
    if waits:
        job.d["answers"][waits["key"]] = str(text)


def table(loop: Loop) -> dict:
    """For the page: the same table as plain data."""
    out = old.table(loop)
    for row in out["steps"]:
        row["piece"] = loop.steps[row["name"]].piece
    return out


def trail(d: dict, level: int = 0) -> list[dict]:
    """What ran, flat, with how deep it stood: for the row the user sees and for reading a run."""
    rows, used = [], {}
    for t in d.get("trace") or []:
        rows.append({"level": level, "piece": d.get("piece", ""), **{k: t[k] for k in ("step", "item", "out", "note", "s")}})
        if t["out"] == "limit":
            continue
        for number, sub in (d.get("subs") or {}).items():
            if number.split(".")[0].split("#")[0] == t["step"] and number not in used:
                used[number] = 1
                rows += trail(sub, level + 1)
                break
    for number, sub in (d.get("subs") or {}).items():
        if number not in used:
            rows += trail(sub, level + 1)
    return rows
