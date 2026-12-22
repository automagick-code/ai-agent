"""Splits a message into steps. The app asks for it once, in a fixed form; the model never has to think of making a plan."""
from __future__ import annotations

import re

from .. import alike
from . import kinds

MOST = 10
_WORK = (r"find(?: out)?|look(?: up| at| for| into)?|search|research|read|check|test|try|run|fix|repair|change|edit|update|add|remove|delete|write|create|make|build|implement|compare|"
         r"recommend|explain|figure out|trace|investigate|review|analy[sz]e|install|refactor|rename|move|summari[sz]e|report|list|count|convert|clean|download|set up|work on|tell me|show me|"
         r"suggest|decide|document|improve|optimi[sz]e|verify|measure")
_VERB = re.compile(rf"\b({_WORK})\b", re.I)
_LISTED = re.compile(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+\S")
_TARGET = re.compile(r"\b(?:write|save|put|store|export|document)\b[^.\n]{0,60}?\b(?:to|in|into|as)\s+[`\"']?([\w./\\:\-]+\.[A-Za-z]\w{0,4})\b", re.I)
_NO_CODE = re.compile(r"\b(?:do\s*n[o']?t|dont|never|without)\s+(?:you\s+)?(?:chang|edit|touch|modif|fix|alter)\w*\s+(?:any\s+|the\s+|my\s+)*(code|files?|anything|nothing)\b", re.I)
_FIX = re.compile(r"\b(?:fix|repair|change|edit|update|add|remove|delete|rename|implement|build|refactor|replace|make (?:it|them|the|all|every|sure)\b[^.]{0,40}\b(?:pass|work))\b", re.I)
_RESET = re.compile(r"\b(?:reset|restore|put (?:it|them|the \w+) back|clean(?:ing)? up|undo)\b", re.I)   # tidying after the job, not the fix itself
_TESTS = re.compile(r"\btests?\b|\bpass(?:es|ing)?\b|\bunittest|\bpytest", re.I)
_ALONE = re.compile(r"\bleave\s+(?:the\s+|my\s+|our\s+|all\s+(?:the\s+)?)?(code|files?|everything|project|it all)\s+(?:completely\s+|exactly\s+)?(?:alone|untouched|unchanged|as (?:it|they) (?:is|are))\b"
                    r"|\b(?:look,? but |just look,? )(?:do\s*n'?t|dont|do not) touch\b", re.I)   # 12-21: "tell me why but leave the code alone" changed the code
_NOTHING = re.compile(r"\b(?:change nothing|don'?t (?:fix|change) (?:anything|it)|do not (?:fix|change) (?:anything|it)|read[- ]only)\b", re.I)

SYSTEM = ("You split the job of a local agent into steps. The agent does them one at a time and forgets the raw material after each step; only the step's result stays. "
          "Answer only in the asked form.")


def needed(message: str) -> bool:
    """Is this worth a plan? Small talk and one simple thing are not: one tool call makes its own step."""
    text = " ".join(str(message or "").split())
    if len(text) < 30:
        return False
    if len(_LISTED.findall(str(message))) >= 2:
        return True
    verbs = {v.lower().split()[0] for v in _VERB.findall(text)}
    return len(verbs) >= 2 or (bool(verbs) and len(text) >= 160) or len(text) >= 600


def hands_off(message: str) -> str:
    """"code" or "all" when the user said not to change code, or nothing at all."""
    text = str(message or "")
    if _NOTHING.search(text):
        return "all"
    found = _NO_CODE.search(text) or _ALONE.search(text)
    return "" if not found else "code" if (found[1] or "").lower() == "code" else "all"


def target(message: str) -> str:
    found = _TARGET.search(str(message or ""))
    return found[1] if found else ""


def question(message: str, allowed: list[str], project: str = "", open_steps: list[dict] = ()) -> str:
    """What the model is asked."""
    rows = [f"- {k}: {kinds.KINDS[k][0]}" for k in allowed]
    return "\n".join(
        (["Project: " + project] if project else [])
        + ["The user's message:", "<<<", str(message)[:12000], ">>>", ""]
        + (["Steps that are still open from before:", *(f"- {s['kind']}: {s['title']}" for s in open_steps), "Give only the steps that come on top of these.", ""] if open_steps else [])
        + ["Split the job into steps. A step is ONE thing to find out or to do, with one result. Use as few as possible, 8 at most, in the order they have to happen.", "",
           "Kinds:", *rows, "",
           "- Everything about the outside world (products, models, versions, sizes, prices, what other programs do) is a web step, one step per question. Never from memory." if "web" in allowed else "",
           "- Everything about the user's own files or code is a find or understand step before anything is changed or written.",
           "- What the user wants in the end (a file, a change, a recommendation) comes last.",
           "- If the user gave a list, keep it: one step per point, in that order.",
           "- No steps for planning, for reading this message, or for telling the user the result. That happens by itself.",
           "- what: say exactly what to find out or do, with the user's own names. One sentence.",
           "- This job needs tools: give at least one step."])


def shape(allowed: list[str]) -> dict:
    return {"type": "object", "required": ["steps"], "properties": {"steps": {"type": "array", "minItems": 1, "maxItems": MOST, "items": {
        "type": "object", "required": ["kind", "what"], "properties": {"kind": {"type": "string", "enum": allowed}, "what": {"type": "string"}}}}}}


_FILE = re.compile(r"\b[\w.-]+\.(?:md|txt|csv|json|py|html|docx?)\b", re.I)
_TELL = re.compile(r"^(?:tell|report|inform|present|give|answer|show|summari[sz]e)\b.{0,60}\b(?:the user|to user|back)\b", re.I)


def twin(kind: str, what: str, others: list[dict]) -> dict | None:
    """A step that already asks the same. others: dicts with kind and title."""
    mine = alike.parts(what)
    for other in others:
        theirs = alike.parts(other["title"])
        if " ".join(what.lower().split()) == " ".join(other["title"].lower().split()):
            return other
        same_side = other["kind"] == kind or {other["kind"], kind} <= {"find", "understand"}
        if same_side and (alike.covers(theirs, mine) or alike.close(theirs, mine) >= 0.72) and mine[1] == theirs[1]:
            return other
    return None


def tidy(rows, message: str, allowed: list[str], have: list[dict] = ()) -> list[tuple[str, str]]:
    """Cleans what came back: known kinds only, nothing twice, nothing the app does itself, and the file the user asked for."""
    out: list[dict] = []
    for row in rows or []:
        kind, what = kinds.split(row)
        if len(what) < 4 or _TELL.search(what):
            continue
        if kind == "write" and not target(message) and not _FILE.search(what):
            continue                                  # "tell me" is the answer at the end, not a file (12-18 run E wrote BUGS_FIXED.md)
        if kind not in allowed:
            kind = next((k for k in ("find", "check", "decide") if k in allowed), "decide")
        if not twin(kind, what, [*have, *out]):
            out.append({"kind": kind, "title": what[:400]})
    if _FIX.search(message) and not hands_off(message) and "change" in allowed and (out or have) and not any(s["kind"] in ("change", "write") for s in [*have, *out]):
        out.append({"kind": "change", "title": "Make the fix or change the user asked for (see JOB), resting on what the steps above found"})
    last = max((i for i, s in enumerate(out) if s["kind"] == "change" and not _RESET.search(s["title"])), default=-1)   # 12-18: no "confirm all pass" after a reset
    if last >= 0 and _TESTS.search(message) and "check" in allowed and not any(s["kind"] == "check" for s in out[last:]):
        out.append({"kind": "check", "title": "Run the tests and confirm they all pass after the change"})
    file = target(message)
    if file and "write" in allowed and not any(s["kind"] in ("write", "change") for s in [*have, *out]) and (out or have):
        out.append({"kind": "write", "title": f"Write the result to {file}"})
    return [(s["kind"], s["title"]) for s in out[:MOST]]


def default(message: str, allowed: list[str]) -> list[dict]:
    """When the model gives no plan (12-18 run A: {"steps": []}): plain steps from the message itself."""
    rows = []
    if "web" in allowed and kinds.guess(message) == "web":
        rows.append({"kind": "web", "what": "Look up online what the user asked about"})
    rows.append({"kind": "find", "what": "Find the files and places the job is about"})
    if _TESTS.search(message) and "check" in allowed and _FIX.search(message):
        rows.append({"kind": "check", "what": "Run the tests to see which fail and why"})
    rows.append({"kind": "understand", "what": "Work out the cause or the answer (file, line, what it does)"})
    return rows


def make(ask, message: str, allowed: list[str], project: str = "", open_steps: list[dict] = ()) -> list[tuple[str, str]]:
    rows = []
    for _try in range(2):                         # an empty plan is asked once more, then the app makes one
        answer = ask(question(message, allowed, project, open_steps), shape(allowed), SYSTEM)
        rows = (answer or {}).get("steps") or []
        if rows or open_steps:
            break
    if not rows and not open_steps:
        rows = default(message, allowed)
    return tidy(rows, message, allowed, list(open_steps))
