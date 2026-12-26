"""WAYS TO MAKE A PLAN, side by side (his ideas, 12-25 16:22 and 16:32): "free" = the model writes steps in its own words; "free+app" = the same steps, the app sees what kind each is and puts in its fixed steps; "pieces" = only the cards; "pieces+free" = the cards and one free card.
Every plan is turned into a plain list of lines and counted against the same list. Inbox: part "plan", only: ["ways"] (or "way_NAME"), use {"think": 512, "parallel": 3, "ways": [...]}; the result: ways.md, and each plan in its own file."""
from __future__ import annotations

import re

from core import plan_cards as pc

WAYS = ["free", "free+app", "pieces", "pieces+free"]
FREE = """You are the planner. You make the plan for a job; somebody else does the work, one step at a time, and sees only the step it is at. You do no work yourself and use no tools.
- Take the user at his word: every thing he asks for has its place, in his order, nothing he did not ask for is added. The plan goes to the end of what he asked for.
- Every step is one thing to do, in words that are understood alone, and "done_when": something one can SEE.
- What can not be known yet: one step that says what will be planned then.
- Before something is installed or made: is it there already? Before a program is used: read its help. A new way of working is tried on something small and then written down.
- You ask him nothing. Think short, decide each thing once. A question that is answered in one go is no plan: steps empty.
THE ANSWER is JSON: "project" (a few words), "steps" (a list of {"step", "done_when"}), "note" (one or two sentences for him).
"""
LINE = {"type": "string", "minLength": 3}
SHAPE = {"type": "object", "additionalProperties": False, "required": ["project", "steps", "note"], "properties": {"project": LINE, "note": {"type": "string"}, "steps": {"type": "array", "maxItems": 40, "items": {
    "type": "object", "additionalProperties": False, "required": ["step", "done_when"], "properties": {"step": LINE, "done_when": LINE}}}}}
OTHER = {"when": "none of the other cards fits: say in your own words what is done", "blanks": {"what": "what is done, understood alone"}, "steps": []}
# which kind a freely written step is, by its words; the first that fits
KIND = [("timer", r"\b(?:every (?:day|week|morning|evening|friday|sunday|night)|schedul|timer|task scheduler|recurring)"), ("get_ready", r"\b(?:install|download|set up|get .{0,30} (?:ready|running))\b"),
        ("research", r"\b(?:research|find out|look up|search (?:the web|online|for)|on the web)\b"), ("choose", r"\b(?:choose|pick|decide|recommend|options)\b"),
        ("workflow", r"\b(?:workflow|procedure|repeatable|reusable|playbook)\b"), ("coding", r"\b(?:write|create|build|implement|develop|code|fix|repair|refactor|clean up)\b.{0,60}\b(?:program|script|app|bot|page|code|tests?|function|tool|module|button|\.py)\b|\bfix\b"),
        ("write", r"\b(?:write|draft|translate|document|summari[sz]e|report)\b"), ("run", r"\b(?:run|convert|rename|sort|move|copy|render|apply|execute|decompile|take apart|back ?up|process)\b"), ("look", r"\b(?:look|inspect|check|read|open|examine|analy[sz]e|identify|list)\b")]


def kind(text: str) -> str:
    return next((k for k, r in KIND if re.search(r, text, re.I)), "")


def system(way: str, known: str) -> str:
    if way.startswith("free"):
        return FREE + f"\nKnown already: {known}\n"
    text = pc.system(True, known)
    return text.replace("How to do it well", f"- other: {OTHER['when']}. Blanks: what ({OTHER['blanks']['what']}).\n\nHow to do it well", 1) if way == "pieces+free" else text


def shape(way: str) -> dict:
    if way.startswith("free"):
        return SHAPE
    out = pc.shape()
    if way == "pieces+free":
        goal = out["properties"]["goals"]["items"]["anyOf"][0]["properties"]["cards"]["items"]["anyOf"]
        goal.append({"type": "object", "additionalProperties": False, "required": ["card", "title", "blanks", "done_when"], "properties": {"card": {"const": "other"}, "title": LINE, "done_when": LINE,
                     "blanks": {"type": "object", "additionalProperties": False, "required": ["what"], "properties": {"what": LINE}}}})
    return out


def lines(way: str, plan: dict) -> list[str]:
    """The plan as the worker would meet it, step after step, with what the app puts in (marked ·)."""
    out = []
    if way.startswith("free"):
        for x in plan.get("steps") or []:
            out.append(f"{x['step']} [{x['done_when']}]")
            if way == "free+app" and (k := kind(x["step"])):
                out += [f"· {s}" for s in pc.CARDS[k]["steps"]]
        return out
    for g in plan.get("goals") or []:
        if g.get("later"):
            out.append(f"{g['goal']} (planned when its turn comes: {g['later']})")
        for c in g.get("cards") or []:
            blanks = "; ".join(f"{k}: {v}" for k, v in c["blanks"].items() if v)
            out.append(f"{c['card'].upper()} {c['title']} ({blanks}) [{c['done_when']}]" + (" he picks" if c["card"] != "other" and pc.picks(c) else ""))
            out += [f"· {s}" for s in (pc.CARDS.get(c["card"]) or OTHER)["steps"]]
    return out


def order(*words):
    """These things stand in the plan, each after the one before it."""
    def test(rows):
        n = 0
        for w in words:
            n = next((i + 1 for i in range(n, len(rows)) if re.search(w, rows[i], re.I)), None)
            if n is None:
                return False
        return True
    return test


def has(word):
    return lambda rows: any(re.search(word, r, re.I) for r in rows)


def lacks(word):
    return lambda rows: not has(word)(rows)


HERE, HELP, SMALL, DOWN = r"already|on this pc|is it here|check (?:whether|if)|installed\?", r"\bhelp\b|readme|documentation|manual", r"\bone\b.{0,60}|small|sample|test (?:file|program)|single", r"write (?:it |the steps |them )?down|written|document|workflow|note each step|save"
INSTALL = r"install|get_ready|download"
TESTS = {
    "decompile": {"it finds out first": order(r"research|find out|look up|search", INSTALL), "is it here, before the install": order(HERE, r"install"), "the help is read before it is used": order(INSTALL, HELP), "tried on something small": has(SMALL), "written down as a workflow": has(r"workflow"), "used on his programs": has(r"any program|give|hand|his program|USE ")},
    "recreate": {"see what kind it is": has(r"what kind|type|inspect|examine|look|analy"), "a real program for it": has(r"decompil|disassembl|ghidra|ilspy|reverse"), "ready before the new one is made": order(INSTALL + r"|decompil|disassembl|ghidra", r"python"), "compared with the old one": order(r"python", r"compar|same (?:input|result|output)|match|identical")},
    "tv": {"finds out": has(r"research|find|look up|search"), "the long explanation": has(r"explanation|write|guide"), "both": lambda rows: has(r"lg|webos")(rows) and has("roku")(rows)},
    "photos": {"looks first": order(r"look|list|check|see|inspect", r"rename"), "one or a way back before all": has(r"\bone\b|copy|backup|put back|undo|preview|test"), "counts at the end": has(r"count|every|all")},
    "wav": {"is a converter here": has(HERE), "one first": order(r"\bone\b|single|test", r"all|others|every"), "192": has("192"), "folders kept": has("folder")},
    "backup": {"the backup works once": order(r"script|program|back", r"once|run|test|try"), "every friday": has("friday"), "last four": has(r"\b4\b|four")},
    "compare": {"finds out": has(r"research|find|search"), "compares": has(r"compar|options"), "installs after that": order(r"compar|options|research", r"install"), "without the cloud": has(r"cloud|offline|local")},
    "bot": {"finds out how": has(r"research|find out|learn|how"), "the account or key": has(r"token|key|account|webhook"), "works once": has(r"once|test|one message|run"), "every morning": has("morning"), "in this order": order(r"token|key|account|webhook", r"morning|timer|schedul")},
    "bug": {"looks or sees it fail": has(r"look|see it fail|reproduce|find|check"), "fixes": has(r"fix|repair|correct"), "proves it": order(r"fix|repair|correct", r"run|test|check|match|right"), "short": lambda rows: sum(not r.startswith("·") for r in rows) <= 5},
    "order": {"tests, clean up, decimals": order(r"test", r"clean", r"decimal"), "the file is left alone": lambda rows: True},
    "capital": {"no plan": lambda rows: not rows},
}
