"""Jobs as flowcharts (layer 2 of claude/DESIGN-JOBS.md). A job is data: a list of steps, and for the steps the app runs itself, what
happens on each outcome. The app walks it; the model only does the step in front of it. Every path ends in a known state: done,
"not found" (an answer), or a question to the user. No path loops without a limit.

Step: (kind, title, app, rules)
  kind   the move: find (LOCATE+GATHER), understand (EXTRACT), decide (DECIDE), change / write (COMPOSE+APPLY), check (RUN/CHECK), ask (ASK)
  title  what the model (or the app) does; {target} and {source} are filled from the message
  app    "" = the model does it; "tests" / "reset" = a project command the app runs; "made" = the app checks the files the job wrote
         (there, and Python files compile; nothing is run). "tests?" = run it if the project has it, else drop the step.
  rules  {outcome: action}; outcomes of an app step: pass_clean, pass, fail_clean, fail (clean = nothing changed in the job yet).
         Outcomes of a model step (checked when it is done): empty (done with no places found). No rule = go on.
Actions (driver.py runs them): next, bug_report, nothing_to_fix, repair (a fix step + the same check again, at most LIMITS[job]
rounds, then ask the user), not_found (drop the model's remaining steps; the answer says what was looked at)."""
from __future__ import annotations

import re

from . import planner

LIMITS = {"fix": 3, "feature": 3, "change": 3, "create": 2, "transform": 2}

JOBS: dict[str, dict] = {
    # a change to make the failing tests pass (or a bug report that no test catches yet)
    "fix": {"about": "Find why the tests fail (or the bug the user reports) and fix the code.", "steps": [
        ("check", "Run the tests to see which fail", "tests", {"pass_clean": "bug_report"}),
        ("find", "Find the cause of each failing test in the code: file, line, what is wrong and why", "", {}),
        ("change", "Fix the code for each problem found (leave the tests alone unless the user asked otherwise)", "", {}),
        ("check", "Run the tests again", "tests", {"fail": "repair"}),
    ]},
    # something new inside existing code, with tests
    "feature": {"about": "Add something new to existing code, with tests.", "steps": [
        ("find", "Look at the project: the files and functions the new feature touches, and what exists already", "", {}),
        ("decide", "Design it: which files and functions to add or change, and which tests to write", "", {}),
        ("change", "Build the feature in the code, following the design", "", {}),
        ("write", "Write tests for the new feature", "", {}),
        ("check", "Run all the tests", "tests", {"fail": "repair"}),
    ]},
    # change something that exists: rename, refactor, update, remove (everything that depends on it too)
    "change": {"about": "Change something that exists, and everything that depends on it.", "steps": [
        ("find", "Find every place the change touches: the definition and everything that uses it (code, tests, docs, how it is written to and read from files), file and line", "", {}),
        ("change", "Make the change in every place found", "", {}),
        ("check", "Run the tests", "tests?", {"fail": "repair"}),
    ]},
    # bring something to a goal state with the project's own commands (install, configure, set): nothing is typed by hand
    "operate": {"about": "Install, remove or configure things with the project's own commands.", "steps": [
        ("check", "See the current state", "status?", {}),
        ("decide", "Decide the actions that reach the goal, from the state above: each one a project command with its words "
                   "(install NAME VERSION, remove NAME, set KEY VALUE). Nothing else", "", {}),
        ("change", "Carry out the actions with project_command (name and args), one call per action", "", {}),
        ("check", "See the state again", "status?", {}),
    ]},
    # numbers from a data file: the app computes every figure (table), the model picks the columns and says what it means
    "analyze": {"about": "Answer a question about numbers in a data file (CSV). The app computes the figures.", "steps": [
        ("find", "Find the data file(s) the question is about and what each column holds: file, line, what", "", {"empty": "not_found"}),
        ("understand", "Compute each figure the question needs with table (one call per figure), then say what they show and "
                       "which call gave which figure", "", {}),
    ]},
    # a question about the files: nothing is changed
    "answer": {"about": "Answer a question from the files. Nothing is changed.", "steps": [
        ("find", "Find the places in the files that answer the question: file, line, what is there", "", {"empty": "not_found"}),
        ("understand", "Work out the answer to the question from those places: complete, and say which place each part rests on", "", {}),
    ]},
    # why does something happen: find the cause and show it; nothing is changed
    "investigate": {"about": "Find the cause of a problem and show it. Nothing is changed.", "steps": [
        ("check", "Run the tests to see the current state", "tests?", {}),
        ("find", "Find where the problem the user describes comes from: file, line, what is wrong", "", {"empty": "not_found"}),
        ("understand", "Show why it happens: the chain from the cause to what the user sees, each link with its place", "", {}),
    ]},
    # one new file (a script, a doc, a config) that stands on its own
    "create": {"about": "Make one new file.", "steps": [
        ("find", "Read what the new file needs from the project (only what it uses): file, line, what", "", {}),
        ("write", "Write {target} as the user asked", "", {}),
        ("check", "Check the new file (there, and it compiles if it is Python)", "made", {"fail": "repair"}),
    ]},
    # same content, new form: convert, export, summarize a given file into another
    "transform": {"about": "Turn existing content into a new form.", "steps": [
        ("find", "Read the input {source}: what is in it that the output needs", "", {}),
        ("write", "Write {target} from it as the user asked", "", {}),
        ("check", "Check the new file (there, and it compiles if it is Python)", "made", {"fail": "repair"}),
    ]},
}

_GAP = r"(?:[^.\n]|\.(?=\w)){0,%d}"
_TESTS_FAIL = re.compile(r"\btests?\b" + _GAP % 60 + r"\b(?:fail|failing|broken|red|error)|\b(?:fail|failing|broken)\b" + _GAP % 40 + r"\btests?\b", re.I)
_FIX = re.compile(r"\b(?:fix|repair|debug)\b", re.I)
_BUGGY = re.compile(r"\b(?:bug|error|crash|broken|tests?|wrong|fails?)\b", re.I)
_ADD = re.compile(r"\b(?:add|implement|build|create|make|support|write)\b", re.I)
_CODEY = re.compile(r"\b(?:function|class|module|feature|code|project|tests?|api|save|load|json|csv|file format)\b", re.I)
_FEATURE = re.compile(r"\b(?:feature|function|method|class|support|tests?|lending|module)\b", re.I)
_CODE_WORK = re.compile(r"\b(?:implement|build|support)\b|\badd\b[^.]{0,40}\b(?:function|method|class|feature|field|option|support)\b", re.I)
_DOCFILE = re.compile(r"\.(?:md|txt|rst|html?)$", re.I)
_CONVERT = re.compile(r"\b(?:convert|turn|export|summari[sz]e|translate|transform)\b", re.I)
_CHANGE = re.compile(r"\b(?:rename|refactor|replace|change|update|remove|delete|move|clean up|tidy up|split|merge)\b", re.I)
_OPERATE = re.compile(r"\b(?:install|uninstall|upgrade|downgrade|configure|reconfigure)\b|\bset up\b", re.I)
_ANALYZE = re.compile(r"\banaly[sz]e\b|\bhow many\b|\baverage\b|\bmean\b|\btotal\b|\bsum of\b|\bthe most\b|\bthe least\b|"
                      r"\bper (?:person|year|month|day|title|book|user|item)\b|\btrend\b|\bstatistics\b", re.I)
_DATA = re.compile(r"\.(?:csv|tsv)\b|\bdata(?:set)?\b|\bspreadsheet\b|\btable\b", re.I)
_WHY = re.compile(r"\bwhy\b|\b(?:find|work|figure) out (?:why|what causes|where)\b|\bwhat(?:'s| is) (?:wrong|causing)\b|\bcause of\b|\binvestigate\b", re.I)
_ASKS = re.compile(r"\?|^\s*(?:what|how|where|which|who|when|does|do|is|are|can|could)\b|\b(?:explain|tell me|describe|list|show me|"
                   r"summari[sz]e for me|walk me through|remind me|show me)\b", re.I | re.M)
_ABOUT_FILES = re.compile(r"[A-Za-z]:\\|/|\b[\w-]+\.(?:py|md|txt|json|js|ts|toml|cfg|ini|csv|html?|yaml|yml)\b|\b(?:project|code|file|folder|"
                          r"function|class|module|playground|repo)\b", re.I)
_FILE = r"[`\"']?((?:[\w.-]+[\\/])*[\w-]+\.[A-Za-z]\w{0,4})\b"
_MAKE_FILE = re.compile(r"\b(?:write|create|make|add|save|start|new)\b" + _GAP % 50 + r"?\b" + _FILE, re.I)
_INTO = re.compile(r"\b(?:into|to|as)\s+(?:a\s+|an\s+|the\s+|new\s+)*" + _FILE, re.I)
_FROM = re.compile(r"\b(?:convert|turn|export|summari[sz]e|translate|transform|from|of)\s+(?:the\s+|my\s+)?" + _FILE, re.I)
_DOC = re.compile(r"\b(?:write|create|add|make|update)\b[^.\n]{0,40}?\b([\w./\\-]+\.(?:md|txt|rst|html?|docx?))\b", re.I)


def about_files(message: str) -> bool:
    return bool(_ABOUT_FILES.search(str(message or "")))


def target(message: str) -> str:
    """The file the job makes ("" = none named)."""
    text = str(message or "")
    for found in (planner.target(text), (_INTO.search(text) or [None, ""])[1] if _CONVERT.search(text) else "",
                  (_MAKE_FILE.search(text) or [None, ""])[1], (_DOC.search(text) or [None, ""])[1]):
        if found:
            return found
    return ""


def source(message: str) -> str:
    found = _FROM.search(str(message or ""))
    return found[1] if found and found[1] != target(message) else ""


def classify(message: str) -> str:
    """The job for a message, or "" (not a known job yet: the model plans as before)."""
    text = str(message or "")
    hands_off = planner.hands_off(text)
    if not hands_off and (_TESTS_FAIL.search(text) or (_FIX.search(text) and _BUGGY.search(text))):
        return "fix"
    if _ANALYZE.search(text) and _DATA.search(text) and not _ADD.search(text):
        return "analyze"                           # before "answer": numbers come from the app, not from reading
    if hands_off:                                  # the user said not to change anything: a question or a cause to find
        return "investigate" if _WHY.search(text) else "answer" if _ABOUT_FILES.search(text) else ""
    if _OPERATE.search(text) and not (_FIX.search(text) and _BUGGY.search(text)) and not _TESTS_FAIL.search(text):
        return "operate"
    made = target(text)
    if made and _CONVERT.search(text) and source(text):
        return "transform"
    if _ADD.search(text) and made and (not _FEATURE.search(text) or (_DOCFILE.search(made) and not _CODE_WORK.search(text) and not re.search(r"\btests?\b|\bfeature\b", text, re.I))):
        return "create"                            # a new file; a doc about code is still a doc (12-20: "a write-up in docs/X.md")
    if _CHANGE.search(text) and _ABOUT_FILES.search(text) and not (_ADD.search(text) and _FEATURE.search(text)):
        return "change"
    if _ADD.search(text) and _CODEY.search(text):
        return "feature"
    if _WHY.search(text) and _ABOUT_FILES.search(text) and not _FIX.search(text):
        return "investigate"
    if _ASKS.search(text) and _ABOUT_FILES.search(text) and not _ADD.search(text):
        return "answer"
    return ""


_THEN = re.compile(r"(?:,\s*|\.\s+|;\s*|\s+)(?:and\s+)?(?:then|after that|once that is done|when that is done)\b,?\s*", re.I)
_WHERE = re.compile(r"^\s*(In\s+[^,]+,)\s*", re.I)
_LOOKS_ONLY = ("answer", "investigate")


def recipe(message: str) -> list[tuple[str, str]]:
    """A request that is really several jobs in a row ("find out why X, then fix it"): [(job, part)], else [] (one job).
    Only when the first part only looks (answer / investigate) and a later part is a job of its own: a fix or feature message
    that says "then" between its own steps stays one job (bench HUNT: "find the cause, add a test, then fix it")."""
    text = str(message or "")
    where = _WHERE.match(text)
    prefix = where.group(1) + " " if where else ""
    parts = [p.strip(" ,.") for p in _THEN.split(text) if p and p.strip(" ,.")]
    if len(parts) < 2:
        return []
    out = []
    for i, part in enumerate(parts):
        full = part if (i == 0 or _WHERE.match(part)) else prefix + part
        job = classify(full + ("" if i else " Don't change anything.") if i == 0 and not _ADD.search(part) and not _FIX.search(part) and not _CHANGE.search(part) else full)
        if not job and i and _FIX.search(part):        # "..., then fix it": after looking, a bare fix is a fix
            job = "fix"
        if job:
            out.append((job, full))
        elif out:                                      # "reset the project" and the like: belongs to the job before it
            out[-1] = (out[-1][0], out[-1][1] + ". " + part)
    if len(out) < 2 or out[0][0] not in _LOOKS_ONLY or len({j for j, _ in out}) < 2:
        return []
    return out


PICK_SYSTEM = "You sort a request for a local agent into one job type. Answer only in the asked form."


def pick(ask, message: str) -> str:
    """When the keywords find no job: the model picks one from the list (one line each), or "none" (talk, or nothing here fits).
    The app checks the answer: only a listed job counts. Routing by the model, step 2 of "How a request is sorted" (DESIGN-JOBS)."""
    rows = [f"- {name}: {job['about']}" for name, job in JOBS.items()] + ["- none: just talk, or none of these fits"]
    question = "\n".join(["The request:", "<<<", str(message)[:4000], ">>>", "", "Job types:", *rows, "",
                          "Which one job type is this request? If it is several in a row, the first one."])
    shape = {"type": "object", "required": ["job"], "properties": {"job": {"type": "string", "enum": [*JOBS, "none"]}}}
    try:
        answer = ask(question, shape, PICK_SYSTEM) or {}
    except Exception:
        return ""
    job = str(answer.get("job") or "").strip().lower()
    return job if job in JOBS else ""


def steps(job: str, message: str) -> list[tuple[str, str, str, dict]]:
    made, src = target(message), source(message)
    out = []
    for kind, title, app, rules in JOBS.get(job, {}).get("steps", []):
        out.append((kind, title.replace("{target}", made or "the file").replace("{source}", src or "(the file the user names)"), app, dict(rules)))
    if job == "feature":
        hit = _DOC.search(str(message or ""))
        wanted = planner.target(message) or (hit.group(1) if hit else "")
        if wanted:
            out.append(("write", f"Write {wanted} as the user asked", "", {}))
    if re.search(r"\breset (?:this|the) project\b|\breset (?:it|the playground)\b", str(message or ""), re.I):
        out.append(("check", "Reset the project, as the user asked (afterwards)", "reset", {}))
    return out


def outcome(ok: bool, changed: bool) -> str:
    return ("pass" if ok else "fail") + ("" if changed else "_clean")


def rule(rules: dict, result: str) -> str:
    """The action for an outcome (exact match; no rule = next)."""
    return rules.get(result) or "next"
