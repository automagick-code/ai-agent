"""What all steps of saved@v1 share: the notes of a run, his folder, a question to him."""
from __future__ import annotations

import re
from pathlib import Path

from ... import blanks, finders, tools, workflows
from ...engine import Waiting

FIX, HEALS, ASKS, STEPS = 3, 2, 3, 60                 # tries of FIX IT in a step; questions what has changed; times he is asked for one step; steps with all that is put in
MANY, FILES = 400, 5000                              # how often a step of this loop may come; files of one folder
STOP = re.compile(r"^\W*(?:stop|no|cancel|forget it|never ?mind|leave it|end)\b", re.I)


class Aside(Exception):
    """Only he can say it, and he is not there: this step waits, others go on."""


def here(s) -> dict[str, Path]:
    """The folder of the workflow, as it is now."""
    folder = s.d.get("folder")
    if folder and Path(folder).is_dir():
        s.job.root = Path(folder)
    if s.job.box is not None:
        finders.ready(s.job)
    return finders.everything(s.job)


def state(s, n: str | None = None) -> dict:
    return s.d["states"].setdefault(n or s.d["n"], {"is": "open", "tried": [], "said": "", "asks": 0})


def step(s) -> dict:
    return next(x for x in s.d["steps"] if x["n"] == s.d["n"])


def write(s) -> None:
    """What was done so far, beside the workflow: another run must know it."""
    workflows.did(s.job.base, s.d["name"], s.d["run"])


def ask_him(s, question: str, choices=(), exact: str = "") -> str:
    try:
        return s.ask_user(question, choices, exact=exact)
    except Waiting as w:
        if not s.args.get("there", True) and s.d.get("n") and not s.d.get("second"):
            raise Aside() from None
        raise waiting(s, w) from None


def waiting(s, w: Waiting) -> Waiting:
    """The question, and before it what is done already: he was not there and does not know."""
    workflows.rest(s.d["run"]["id"])
    done = [x["what"][:120] for x in s.d.get("steps") or [] if state(s, x["n"])["is"] == "done"]
    return Waiting(w.key, f"The workflow \"{s.d['name']}\" needs you." + (f" Done so far: {'; '.join(done)}." if done else "") + f"\n\n{w.question}", w.choices, w.why) if not s.args.get("there", True) else w


def remark(s, text: str) -> None:
    if text not in s.d["remarks"]:
        s.d["remarks"].append(text)


def fill(s, value, more: dict | None = None):
    return blanks.fill(value, {**s.d["values"], **(more or {})}, tools.WINDOWS)


def fill_plain(s, text: str) -> str:
    """In words he reads: a blank without a value by its name."""
    return blanks.MARK.sub(lambda m: str(s.d["values"].get(m[1]) or m[1].replace("_", " "))[:120], text)


def args_of(r: dict) -> dict:
    return r.get("given") or {}
