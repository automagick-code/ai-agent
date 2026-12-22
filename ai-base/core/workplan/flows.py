"""Job types and their ready-made step lists (the driver, see claude/DESIGN-DRIVER.md). The app sorts the message into a type and
walks its flow; the model only does the step in front of it. Steps marked app=... are run by the app itself (project commands).

A flow is a list of steps: (kind, title, app) where app is "" (the model does it) or a project command name ("tests", "reset").
Branches live in the manager (_drive): a test run that fails after a change adds "fix what still fails" + "run the tests again"
(at most FIX_ROUNDS times), the first test run of a fix job that already passes ends the job when the user said tests fail (else
it is a bug report: find the cause, show it with a test if asked, fix it, run the tests; bench 12-19 bug_hunt), a missing project command becomes a
step for the model with a plain note."""
from __future__ import annotations

import re
from pathlib import Path

from . import clauses, jobs, planner

FIX_ROUNDS = 3
_RESET = re.compile(r"\breset (?:this|the) project\b|\breset (?:it|the playground)\b", re.I)
_GAP = r"(?:[^.\n]|\.(?=\w)){0,%d}"        # any text in the same sentence; a dot inside a file name (test_export.py) is not an end
_TESTS_FAIL = re.compile(r"\btests?\b" + _GAP % 60 + r"\b(?:fail|failing|broken|red|error)|\b(?:fail|failing|broken)\b" + _GAP % 40 + r"\btests?\b", re.I)
_FIX = re.compile(r"\b(?:fix|repair|debug|why)\b", re.I)
_ADD = re.compile(r"\b(?:add|implement|build|create|make|support|write)\b", re.I)
_DOC = re.compile(r"\b(?:write|create|add|make|update)\b[^.\n]{0,40}?\b([\w./\\-]+\.(?:md|txt|rst|html?|docx?))\b", re.I)
_CODEY = re.compile(r"\b(?:function|class|module|feature|code|project|tests?|api|save|load|json|csv|file format)\b", re.I)

FLOWS = {name: [(k, t, a) for k, t, a, _ in job["steps"]] for name, job in jobs.JOBS.items()}   # the jobs as plain step lists

# what each kind of step must say when it is done (the done tool's fields; the note shows them)
FIELDS = {
    "find": "answer: what you found. items: one entry per problem or place, each with file, line and what (what is wrong or what is there).",
    "understand": "answer: how it works or what causes it. items: file, line and what, for each place it rests on.",
    "decide": "answer: the design or decision, complete (files, functions, tests), resting on the results above.",
    "change": "answer: what you changed and why, one line per change.",
    "write": "answer: what you wrote and where.",
    "web": "answer: what you found, with the source address for each fact.",
    "check": "answer: what the run showed.",
}

# the tools offered per kind of step (only the ones that exist are given)
TOOLS = {
    "find": ("look", "read_file"),            # look = the app searches and reads (moves.py); read_file for a whole big file
    "understand": ("look", "read_file"),
    "decide": ("read_file",),
    "change": ("look", "read_file", "edit_file", "write_file", "undo"),   # operate jobs get project_command here too (driver._offer)
    "write": ("look", "read_file", "write_file", "edit_file"),
    "web": ("web_search", "web_fetch"),
    "check": ("run_command", "read_file"),
    "ask": (),
}


def classify(message: str) -> str:
    """The job for a message (jobs.py), or "" (not a known job yet: the model plans as before)."""
    return jobs.classify(message)


def steps(flow: str, message: str) -> list[tuple[str, str, str]]:
    return [(k, t, a) for k, t, a, _ in jobs.steps(flow, message)]


_WANTS_TEST = re.compile(r"\b(?:add|write|make)\b[^.]{0,20}\btests?\b[^.]{0,30}\b(?:shows?|proves?|catch(?:es)?|reproduces?)\b|\breproduce\b", re.I)


LOOK_BUDGET = 6         # calls a find / understand step usually needs; the note says so from the start
LOOK_MAX = 12           # past this, the step offers only done and stuck (12-19: 20 turns of "one final check")
_NAMED = re.compile(r"(?<![\w/\\.:-])((?:[\w.-]+[\\/])*[\w-]+\.(?:py|md|txt|json|js|ts|toml|cfg|ini|csv|html?|yaml|yml))\b", re.I)
_MAKES = r"\b(?:add|write|create|make|new|save|start)\b" + _GAP % 40


def named(message: str) -> list[str]:
    return list(dict.fromkeys(_NAMED.findall(str(message or ""))))


def missing_named(message: str, root: str) -> list[str]:
    """Files the job names (relative to the project, or bare names found nowhere in it) that are not there, leaving out the ones
    the job asks to make. The app checks this before the model starts: 12-19 no_such_file, the model knew at turn 3 and still
    "verified" for 20 turns."""
    if not root or not Path(root).is_dir():
        return []
    text, out = clauses.words(message), []
    for name in dict.fromkeys(_NAMED.findall(text)):
        if re.search(_MAKES + re.escape(name), text, re.I):
            continue
        rel = name.replace("\\", "/")
        if "/" in rel:
            there = (Path(root) / rel).exists()
        else:
            there = (Path(root) / rel).exists() or any(True for _ in _limited(Path(root).rglob(rel), 1))
        if not there:
            out.append(name)
    return out


def _limited(it, n):
    for i, x in enumerate(it):
        if i >= n:
            return
        if "__pycache__" not in x.parts:
            yield x


def reports_failing_tests(message: str) -> bool:
    """The user says tests fail (else it is a bug report: the tests may well pass, the problem is not caught by them yet)."""
    return bool(_TESTS_FAIL.search(str(message or "")))


def wants_test(message: str) -> bool:
    """The user asks for a test that shows the problem."""
    return bool(_WANTS_TEST.search(str(message or "")))


def wants_reset(message: str) -> bool:
    return bool(_RESET.search(str(message or "")))
