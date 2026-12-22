"""The short list (user 12-21 22:25: "I thought there were going to be like 12 things"): the same few big pieces for the user and the model. Each stands for one of
the pieces underneath; which one, the words of the request decide. Tools (own and imported) come on top, as tools."""
from __future__ import annotations

import re

GROUPS = (("Find out", ("research_web", "look_in_files", "work_out_numbers")), ("Decide", ("compare_and_pick", "ask_me")),
          ("Make", ("build_code", "fix_broken", "write_or_convert")), ("Do", ("run_or_set_up", "change_the_app")), ("Repeat", ("do_for_each",)))

_W = {"what": {"type": "text", "about": "what exactly, in words"}}


def _card(name, about, out):
    return {"name": name, "about": about, "in": dict(_W), "out": out, "do": {"step": "find", "title": "{what}"}, "by": "app", "version": 1}


CARDS = {c["name"]: c for c in (
    _card("research_web", "Find something out on the web: searches, opens the best pages, checks the facts, names the sources.", "facts"),
    _card("look_in_files", "Find or explain something in files or code on this PC (where, how, why). Changes nothing.", "text"),
    _card("work_out_numbers", "Compute figures from a data file (counts, sums, averages, rankings).", "table"),
    _card("compare_and_pick", "Weigh options against each other and recommend one, with reasons (looks up what it needs).", "choice"),
    _card("ask_me", "Ask the user something, or for a yes, and wait for the answer.", "reply"),
    _card("build_code", "Make a new program or add to, change or rename something in existing code; writes tests and repeats until they pass.", "changed"),
    _card("fix_broken", "Find out why something in code does not work, repair it, and repeat until the tests pass.", "changed"),
    _card("write_or_convert", "Write one file (a document, a small script, a summary, a list), convert a file, or write the text of a message.", "file"),
    _card("run_or_set_up", "Run a script and keep what it prints, or install, remove or set something up.", "output"),
    _card("change_the_app", "Change one of this app's own settings, or remember or forget something for the user.", "reply"),
    _card("do_for_each", "Split something into parts and do the same for each part (say what the parts are and what to do with each).", "passed"))}


def _has(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, re.I))


def under(name: str, what: str, first: bool, alone: bool) -> list[dict]:
    """The piece or pieces underneath for these words."""
    row = lambda use, words=None: {"use": use, "what": words or what}   # noqa: E731
    if name == "research_web":
        return [row("deep_research" if _has(r"\b(?:deep|everything about|thorough|proper report|in depth|in detail)\b", what) else "research_job" if alone else "search_web")]
    if name == "look_in_files":
        return [row("investigate_job" if _has(r"\bwhy\b|\bcause\b|\bgoes wrong\b|\bfails?\b", what) else "answer_job" if alone or first else "explain" if _has(r"\bhow\b|\bexplain\b|\bwork out\b|\bunderstand\b", what) else "find_in_files")]
    if name == "work_out_numbers":
        return [row("analyze_job")]
    if name == "compare_and_pick":
        return [row("advise_job" if first else "choose")]
    if name == "ask_me":
        return [row("ask_user")]
    if name == "build_code":
        return [row("change_job" if _has(r"\b(?:rename|replace|refactor|move|remove|everywhere)\b", what) and not _has(r"\b(?:add|build|create|new)\b", what) else "feature_job")]
    if name == "fix_broken":
        return [row("fix_job")]
    if name == "write_or_convert":
        if _has(r"\b(?:e-?mail|message|note to|letter|announcement|post)\b", what) and not _has(r"\.\w{2,4}\b", what):
            return [row("communicate_job" if alone else "draft")]
        if first and _has(r"\b(?:convert|turn|export|transform)\b", what):
            return [row("transform_job")]
        return [row("create_job" if first else "write_file")]
    if name == "run_or_set_up":
        return [row("operate_job" if _has(r"\b(?:install|uninstall|upgrade|downgrade|set up|configure|remove|set [\w.]+ to)\b", what) else "run_script")]
    if name == "change_the_app":
        return [row("app_job")]
    if name == "do_for_each":
        inner = "write_file" if _has(r"\b(?:write|summari[sz]e|document|describe)\b", what) else "build_and_test" if _has(r"\b(?:build|code|program|test|fix)\b", what) else "explain"
        return [row("list_parts"), {"each": [{"use": inner, "what": "{item}"}], "max": 10}]
    return [row(name)]


def chain_of(row: dict) -> bool:
    return "loop" in row or "each" in row


def resolve(rows: list[dict]) -> list[dict]:
    """Rows in the words of the short list -> rows of real pieces."""
    out = []
    for i, r in enumerate(rows):
        made = under(r["use"], str(r.get("what") or ""), i == 0, len(rows) == 1) if r.get("use") in CARDS else [r]
        out += [m if chain_of(r) else dict(m, shown={"n": str(i), "use": r.get("use"), "what": str(r.get("what") or "")}) for m in made]      # shown: for the Pieces page (plan.py)
    return out


def shortlist(cards: dict) -> dict:
    """What is offered: the short list, then the user's own pieces and the tools."""
    big = {n: c for n, c in CARDS.items() if n != "research_web" or "search_web" in cards}     # web tools off: not offered
    return {**big, **{n: c for n, c in cards.items() if c.get("by") != "app"}}
