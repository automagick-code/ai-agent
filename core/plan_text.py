"""A new plan in the model's own words (the winner of 12-25, tasks/plan_ways.py): it writes a numbered text, plain code reads it, the app sees what kind each step is and puts in its fixed steps. Ready-made sets for what always goes the same way (his idea, 17:40).
Counted on hard requests: text read by code 89 of 100 points, free steps straight in a form 85, cards only 85. The model as a copyist from text to form lost the half of it."""
from __future__ import annotations

import re

from . import plan_fold

ROLE = """You are the planner. You make the plan for a job; somebody else does the work, one step at a time, and sees only the step it is at. You do no work yourself and use no tools.
- Take the user at his word: every thing he asks for has its place, in his order, nothing he did not ask for is added. The plan goes to the end of what he asked for. What he forbids stands in every step it touches, and only there. A "but" belongs to the thing beside which he said it: "put the dates in one file, but what is printed must not change" is about the dates. Write it into that step with that thing ("the dates print as before"), never as a rule for the whole job.
- Files are named without a folder in front, the job has a folder of its own. A workflow is a file workflows/NAME.md.
- Every step is one thing to do, in words that are understood alone, with the names and folders it needs.
- What can not be known yet: one step that says what will be planned then, and what it waits for.
- Before something is installed or made: is it there already? Before a program is used: read its help. New things are tried on something small first, then on everything. A big work is cut into its parts, one step for each, and what shows that a part is right stands in its DONE WHEN. But a word or name that changes in the whole project is ONE step, however many files it is in: there is a tool that does it in one call, except where it must stay.
- No step only for running the tests, for checking, for a last look, or for whether Python is there (it is): that stands in the DONE WHEN of the step it belongs to. Only a try or test HE asked for in his own words is a step, in his words.
- What he says about the facts can turn out wrong. A step that finds out who, which or how many is DONE WHEN it is known what is really so, never "one name" or "one number". The step that writes it down writes what was found, also when it is not what he expected.
- Many files or long work: time one of them first and work out how long all will take.
- Nothing of his is lost: copy before you change, delete only at the very end when the new thing has been seen to work.
- You ask him nothing. Think short, decide each thing once. A question that is answered in one go is no plan: write only NO PLAN.

Some work always goes the same way. For that there are ready-made sets, the app knows their small steps. Take one by writing its name in capitals at the start of the step; everything else you write in your own words.
RESEARCH: something is found out on the web, with a report. INSTALL: a program: is it here, else install it, start it, read its help. CHOOSE: he picks from real options. WORKFLOW: a way of working is found on a small case, written down, and tried on a second case. USE: a workflow that exists is used on one more thing. TIMER: it is done again and again.

Write plain text, exactly like this, one step after the other, no headings, no sub-lists:
PROJECT: (two to four words, when this is something he will come back to or that grows for days; else none)
1. (the step, one to three sentences) DONE WHEN: (what one can SEE then: a file, a number, a program that starts)
2. ...
NOTE: (one or two sentences for him: what you took for granted)
"""

# which kind a freely written step is, by its words; the first that fits
KIND = [("research", r"^\W*(?:\d+\W+)?RESEARCH\b"), ("get_ready", r"^\W*(?:\d+\W+)?INSTALL\b"), ("choose", r"^\W*(?:\d+\W+)?CHOOSE\b"), ("workflow", r"^\W*(?:\d+\W+)?WORKFLOW\b"), ("use", r"^\W*(?:\d+\W+)?USE\b"), ("timer", r"^\W*(?:\d+\W+)?TIMER\b"),
        ("timer", r"\b(?:every (?:day|week|morning|evening|friday|sunday|night)|schedul|timer|task scheduler|recurring)"), ("get_ready", r"\b(?:install|download|set up|get .{0,30} (?:ready|running))\b"),
        ("research", r"\b(?:research|find out|look up|search (?:the web|online|for)|on the web)\b"), ("choose", r"\b(?:choose|pick|decide|recommend|options)\b"),
        ("workflow", r"\b(?:workflow|procedure|repeatable|reusable|playbook)\b"), ("coding", r"\b(?:write|create|build|implement|develop|code|fix|repair|refactor|clean up)\b.{0,60}\b(?:program|script|app|bot|page|code|tests?|function|tool|module|button|\.py)\b|\bfix\b"),
        ("write", r"\b(?:write|draft|translate|document|summari[sz]e|report)\b"), ("run", r"\b(?:run|convert|rename|sort|move|copy|render|apply|execute|decompile|take apart|back ?up|process)\b"), ("look", r"\b(?:look|inspect|check|read|open|examine|analy[sz]e|identify|list)\b")]


STEP = re.compile(r"^(?:[#*_\s>-]*)(?:step\s*)?(\d{1,2})[.):]\s*[*_]*\s*(.*)$", re.I)
DONE = re.compile(r"(?:^|[\s(*_—-])(?:done[ _]?when|you(?:'ll| will) (?:see|know)(?: it)?|finished when|complete when)[*_`]*\s*[:=—-]?\s*[*_`]*\s*(.+?)$", re.I | re.S)


def read(text: str) -> dict:
    """A plan written as numbered text, read by plain code: nothing is lost or made up on the way into the form (the model as a copyist did both, 12-25). The highest numbered level counts; what stands under a number belongs to it."""
    steps, note, now, indent = [], [], None, None
    text = re.sub(r"(?im)^[\s*#]*project[\s*]*:.*$", "", str(text), count=1)
    for line in text.splitlines():
        m, deep = STEP.match(line), len(line) - len(line.lstrip())
        if m and (indent is None or deep <= indent) and int(m[1]) == len(steps) + 1:
            indent, now = deep, [m[2].strip()]
            steps.append(now)
        elif now is None or re.match(r"^\s*(?:#{1,4}\s|\*\*(?:notes?|rules?|assumptions?)|notes?:)", line, re.I) and not m:
            now = None
            note.append(line.strip())
        elif line.strip():
            now.append(line.strip())
    out = []
    for s in steps:
        whole = " ".join(s)
        done = DONE.search(whole)
        out.append({"step": re.sub(r"[*_`]{2,}", "", whole[:done.start()] if done else whole).strip(" -—(").strip(), "done_when": re.sub(r"[*_`]{2,}", "", done[1]).strip(" )*") if done else ""})
    return {"project": "", "steps": out, "note": " ".join(x for x in note if x)[:600]}


def project(text: str) -> str:
    """The name the planner gives a job that deserves a project; "" = none."""
    m = re.search(r"(?im)^[\s*#]*project[\s*]*:[\s*]*(.+?)[\s*.]*$", str(text))
    name = " ".join(m[1].split()) if m else ""
    return "" if not name or re.match(r"(?:none|no|n/a|-)\b", name, re.I) or len(name) > 60 else name


TEXT = re.compile(r"^\W*(?:write|draft|update|create|add|make)\s+(?:(?:a|an|the|up|short|clear|its|new)\s+)*[`'\"]?(?:readme\b|(?:notes?|manual|guide|letter|summary)\b(?! (?:\w+ )?(?:program|script|app|tool|function|page|module|class)\b))", re.I)      # a README that says how to install something is no install (12-26)


def kind(text: str) -> str:
    text = re.sub(r"^\W*RESEARCH\W+(?=(?:run|count|make|write|test)\b)", "", text, flags=re.I)      # it wrote "RESEARCH: Run the script" (12-25 20:58)
    return next((k for k, r in KIND[:6] if re.search(r, text)), "") or ("write" if TEXT.search(text) else "") or next((k for k, r in KIND[6:] if re.search(r, text, re.I)), "")


HIS = re.compile(r"\b(?:ask (?:him|the user|me)|let (?:him|the user|me)\b|(?:he|the user|i)(?:'ll| will| can| wants? to| want to)? (?:choose|chooses|decide|decides|pick|picks)|show me (?:the |some |a few )?(?:options|ways|choices)|which (?:do|would) (?:you|he)|(?:his|the user's|my) (?:choice|taste|decision))\b", re.I)      # a file format is not his to choose (12-26: three jobs of eight stopped for one)


def system(known: str = "") -> str:
    return ROLE + (f"\nKnown already: {known}\n" if known else "")


def plan(text: str, asked: str) -> dict:
    """The text as the plan the app walks (core/plan_walk.py): one goal with all steps. Later parts become goals of their own when the planner cuts them."""
    got, cards = read(text), []
    for s in got["steps"]:
        words = re.sub(r"^(?:RESEARCH|INSTALL|CHOOSE|WORKFLOW|USE|TIMER)\s*:?\s*", "", s["step"]).strip()
        k = kind(s["step"]) or "other"
        first = re.split(r"(?<=[a-z0-9)\"'])[.:;](?:\s|$)", words, maxsplit=1)[0]
        first = first if len(first) <= 90 else first[:first.rfind(" ", 0, 90)]
        who = {"who": "he" if re.match(r"\W*(?:\d+\W+)?CHOOSE\b", s["step"]) or HIS.search(s["step"]) or HIS.search(asked) else "you"} if k == "choose" else {}
        blanks = {"what": words, **who} if words != first else who
        cards.append({"card": k, "title": first, "blanks": blanks, "done_when": s["done_when"] or "it is there and was looked at"})
    cards = plan_fold.fold(cards, asked)
    note = re.sub(r"^\W*note\W+", "", got["note"], flags=re.I)
    return {"project": " ".join(asked.split())[:60], "asked": [{"what": asked, "gives": "something done"}], "rules": [], "note": note,
            "goals": [{"goal": project(text) or (" ".join(asked.split()[:8]) + (" ..." if len(asked.split()) > 8 else "")), "covers": [1], "cards": cards}] if cards else []}


_HOLD = re.compile(r"\b(?:show me (?:the|your) plan(?: first)?|plan (?:it )?first|(?:wait|hold on|hold off|stop)[\w ,]{0,30}(?:before you (?:start|begin|do)|for my (?:go|ok|okay|yes))|(?:don'?t|do not) (?:start|begin|do anything|build anything)\b[\w ]{0,20}(?:yet|until|before)?|only (?:make|write) (?:a|the) plan)\b", re.I)


def hold(job: str) -> bool:
    """He wants to see the plan before the work begins. Else a plan starts at once (his word 01-01 11:49)."""
    return bool(_HOLD.search(str(job or "")))
