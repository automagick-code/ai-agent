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

from . import planner

FIX_ROUNDS = 3
_RESET = re.compile(r"\breset (?:this|the) project\b|\breset (?:it|the playground)\b", re.I)
_GAP = r"(?:[^.\n]|\.(?=\w)){0,%d}"        # any text in the same sentence; a dot inside a file name (test_export.py) is not an end
_TESTS_FAIL = re.compile(r"\btests?\b" + _GAP % 60 + r"\b(?:fail|failing|broken|red|error)|\b(?:fail|failing|broken)\b" + _GAP % 40 + r"\btests?\b", re.I)
_FIX = re.compile(r"\b(?:fix|repair|debug|why)\b", re.I)
_ADD = re.compile(r"\b(?:add|implement|build|create|make|support|write)\b", re.I)
_DOC = re.compile(r"\b(?:write|create|add|make|update)\b[^.\n]{0,40}?\b([\w./\\-]+\.(?:md|txt|rst|html?|docx?))\b", re.I)
_CODEY = re.compile(r"\b(?:function|class|module|feature|code|project|tests?|api|save|load|json|csv|file format)\b", re.I)

FLOWS: dict[str, list[tuple[str, str, str]]] = {
    "fix": [
        ("check", "Run the tests to see which fail", "tests"),
        ("find", "Find the cause of each failing test in the code: file, line, what is wrong and why", ""),
        ("change", "Fix the code for each problem found (leave the tests alone unless the user asked otherwise)", ""),
        ("check", "Run the tests again", "tests"),
    ],
    "feature": [
        ("find", "Look at the project: the files and functions the new feature touches, and what exists already", ""),
        ("decide", "Design it: which files and functions to add or change, and which tests to write", ""),
        ("change", "Build the feature in the code, following the design", ""),
        ("write", "Write tests for the new feature", ""),
        ("check", "Run all the tests", "tests"),
    ],
}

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
    "find": ("list_folder", "read_file", "search_files", "find_files", "code"),
    "understand": ("read_file", "search_files", "code", "list_folder"),
    "decide": ("read_file",),
    "change": ("read_file", "search_files", "edit_file", "write_file", "undo"),
    "write": ("read_file", "write_file", "edit_file"),
    "web": ("web_search", "web_fetch"),
    "check": ("run_command", "read_file"),
    "ask": (),
}


def classify(message: str) -> str:
    """"fix", "feature" or "" (not a known type yet: the model plans as before)."""
    text = str(message or "")
    if planner.hands_off(text):
        return ""
    if _TESTS_FAIL.search(text) or (_FIX.search(text) and re.search(r"\b(?:bug|error|crash|broken|tests?)\b", text, re.I)):
        return "fix"
    if _ADD.search(text) and _CODEY.search(text):
        return "feature"
    return ""


def steps(flow: str, message: str) -> list[tuple[str, str, str]]:
    out = list(FLOWS.get(flow, []))
    hit = _DOC.search(str(message or ""))
    wanted = planner.target(message) or (hit.group(1) if hit else "")
    if flow == "feature" and wanted:
        out.append(("write", f"Write {wanted} as the user asked", ""))
    if wants_reset(message):
        out.append(("check", "Reset the project, as the user asked (afterwards)", "reset"))
    return out


_WANTS_TEST = re.compile(r"\b(?:add|write|make)\b[^.]{0,20}\btests?\b[^.]{0,30}\b(?:shows?|proves?|catch(?:es)?|reproduces?)\b|\breproduce\b", re.I)


LOOK_BUDGET = 6         # calls a find / understand step usually needs; the note says so from the start
LOOK_MAX = 12           # past this, the step offers only done and stuck (12-19: 20 turns of "one final check")
_NAMED = re.compile(r"(?<![\w/\\.:-])((?:[\w.-]+[\\/])*[\w-]+\.(?:py|md|txt|json|js|ts|toml|cfg|ini|csv|html?|yaml|yml))\b", re.I)
_MAKES = r"\b(?:add|write|create|make|new|save|start)\b" + _GAP % 40


def missing_named(message: str, root: str) -> list[str]:
    """Files the job names (relative to the project, or bare names found nowhere in it) that are not there, leaving out the ones
    the job asks to make. The app checks this before the model starts: 12-19 no_such_file, the model knew at turn 3 and still
    "verified" for 20 turns."""
    if not root or not Path(root).is_dir():
        return []
    text, out = str(message or ""), []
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
