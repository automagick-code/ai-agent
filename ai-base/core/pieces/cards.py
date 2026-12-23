"""The pieces: built in (below), whole jobs (jobs.py) as big pieces, and own ones in config/pieces/<name>.json with their old versions.

A card: name, about (one line for the model), in {slot: {type, about, optional}}, out (one type), do (one of):
  {"step": kind, "title": "... {slot} ..."}   the model does one step (find, understand, web, decide, change, write, ask)
  {"app": "tests" | "reset" | "made" | "sources"}   the app does it with code
  {"job": name}                              a whole job of jobs.py
  {"tool": [way, ...]}                       the app runs a tool; the ways are tried in order (ways.py)
  {"chain": [{"use": piece, "what": text, "fill": {slot: text}, "from": {slot: number}}, ...]}   a workflow: pieces in a row
fail: next | repair | ask | stop. careful: true = the user says yes first. The slot "what" is filled with the words for this use."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from ..workplan import jobs, kinds
from .types import TYPES

APP_STEPS = ("tests", "reset", "made", "sources", "try_tool", "save_piece", "draft_workflow", "propose_knowhow", "try_knowhow", "draft_project", "save_project", "deep_research", "find_out")
FAILS = ("next", "repair", "ask", "stop")
WHAT = {"type": "text", "about": "what exactly, in words"}


def _step(about, kind, title, out, needs=None, **more):
    return dict({"about": about, "in": {"what": WHAT, **(needs or {})}, "out": out, "do": {"step": kind, "title": title}}, **more)


def _use(kind, about, optional=True):
    return {"type": kind, "about": about, "optional": optional}


BUILT_IN: dict[str, dict] = {
    "find_in_files": _step("Find places in the project's files.", "find", "Find in the files: {what}", "places"),
    "explain": _step("Work out how something works, or why, from what was found.", "understand", "Work out: {what}", "text",
                     {"found": _use("facts", "what it rests on")}),
    "search_web": _step("Search the web and open the best pages.", "web", "Search the web: {what}. Note each fact with its address", "facts"),
    "check_facts": _step("Compare the facts found and say which are sure.", "understand", "Check the facts: {what}. Mark each one checked (2 or more "
                         "sources), one source, or not found", "facts", {"facts": _use("facts", "the facts to check", False)}),
    "choose": _step("Weigh the options and pick one, or let the user pick.", "decide", "Decide: {what}. One option clearly best: done with choice "
                    "\"clear\". It depends on the user: choice \"user\"", "choice", {"facts": _use("facts", "what the choice rests on")}),
    "plan_work": _step("Decide how something will be built or changed.", "decide", "Design it: {what}", "text", {"found": _use("facts", "what is known")}),
    "ask_user": _step("Ask the user something and wait for the answer.", "ask", "Ask the user: {what}", "reply"),
    "change_files": _step("Change files that exist.", "change", "Change: {what}", "changed", {"found": _use("places", "the places to change"), "rests_on": _use("text", "what was decided or found out")}, fail="repair"),
    "write_file": _step("Write one new file (a doc, a script, data).", "write", "Write the file: {what}", "file", {"from": _use("text", "what goes in it")}),
    "write_tests": _step("Write tests for code.", "write", "Write tests: {what}", "file", {"code": _use("changed", "the code to test")}),
    "draft": _step("Write a message or text for the user to read, not a file.", "decide", "Write the text: {what}. Put the WHOLE text in done's answer",
                   "text", {"facts": _use("facts", "the facts it needs")}),
    "run_script": _step("Run a script or program and keep what it prints.", "check", "Run it and keep what it prints: {what}", "output",
                        {"script": _use("file", "the script")}),
    "run_tests": {"about": "The app runs the project's tests.", "in": {}, "out": "passed", "do": {"app": "tests"}, "fail": "repair"},
    "check_file": {"about": "The app checks that the written files are there and Python ones compile.", "in": {"file": _use("file", "the file", False)},
                   "out": "passed", "do": {"app": "made"}, "fail": "repair"},
    "reset_project": {"about": "The app resets the project with its own reset command.", "in": {}, "out": "output", "do": {"app": "reset"}},
}
def _flow(about, out, rows, needs=None):
    return {"about": about, "in": {"what": WHAT, **(needs or {})}, "out": out, "do": {"chain": rows}}


# bigger ready-made pieces: whole loops with their own way back up (12-21, user)
BUILT_IN["list_parts"] = _step("Split a big job into separate parts to build one after the other.", "decide", "List the parts of this job, in the order to build them, each one small enough "
                               "to build and test by itself: {what}. In done's answer one part per line, starting with - ; nothing else", "list", {"found": _use("text", "what is known or decided")})
BUILT_IN["tell_user"] = _step("Tell the user the result in plain words, without waiting for an answer.", "decide", "Write what the user should read: {what}. Put the whole text in done's answer", "text",
                              {"rests_on": _use("text", "what it tells about")})
BUILT_IN["bug_hunt"] = _flow("Find out why something keeps failing before the next try.", "text", [
    {"use": "find_in_files", "what": "every place that has to do with why this still fails: {what}"},
    {"use": "explain", "what": "why it still fails, what the tries so far missed, and exactly what has to change: {what}"}])
BUILT_IN["build_and_test"] = _flow("Build or change something in code, with tests, again and again until the tests pass.", "changed", [
    {"use": "plan_work", "what": "{what}"},
    {"use": "change_files", "what": "{what}"},
    {"use": "write_tests", "what": "for {what}"},
    {"use": "run_tests"}, {"loop": [{"use": "change_files", "what": "what the last test run shows is still wrong (nothing if all is well): {what}"}, {"use": "run_tests"}], "until": "passed", "max": 3, "detour": [{"use": "bug_hunt", "what": "{what}"}]}])
BUILT_IN["research_and_decide"] = _flow("Research a question on the web properly, check the facts, and come to a decision with reasons.", "choice", [
    {"use": "search_web", "what": "{what}"}, {"use": "check_facts", "what": "{what}"}, {"use": "choose", "what": "{what}"}])
BUILT_IN["deep_research"] = {"about": "Research one subject in depth on the web: many pages, official docs and source first, every claim checked, a report with a source list (also into a file). Takes 20 to 60 "
                             "minutes: only when the user asks for depth (deep, thorough, everything about, a report).", "in": {"what": WHAT}, "out": "facts", "do": {"app": "deep_research"}}
BUILT_IN["find_out"] = {"about": "The app finds something out by itself, on the web or in the files, and makes the asked output of it; every fact has its proof.", "in": {
    "what": WHAT, "look_in": _use("text", "the places"), "depth": _use("text", "quick or thorough"), "give": _use("text", "what comes out")}, "out": "facts", "do": {"app": "find_out"}}
BUILT_IN["build_in_parts"] = _flow("Build something big: split it into parts, build and test each one, then test everything.", "passed", [
    {"use": "list_parts", "what": "{what}"}, {"each": [{"use": "build_and_test", "what": "{item}"}], "max": 10}, {"use": "run_tests"}])
def _app(about, app, out, **more):
    return dict({"about": about, "in": {}, "out": out, "do": {"app": app}}, **more)


BUILT_IN.update({
    "describe_tool": _step("Describe a new tool in fixed lines, so the app can try and save it.", "decide", "Describe the new tool in the fixed lines shown below: {what}", "text",
                           {"rests_on": _use("text", "how the program is called")}),
    "try_tool": _app("The app tries the described tool with its example.", "try_tool", "passed"),
    "save_piece": _app("The app saves the new piece after the user's yes.", "save_piece", "text"),
    "propose_knowhow": _app("The app and the model work out what each imported command needs before it and after it.", "propose_knowhow", "text"),
    "try_knowhow": _app("The app tries the harmless commands in that order and keeps what works.", "try_knowhow", "text"),
    "draft_project": _app("The app and the model lay out a project: goal, folder, steps.", "draft_project", "text"),
    "save_project": _app("The app makes the project after the user's yes.", "save_project", "text"),
    "draft_workflow": _app("The app and the model lay the pieces for a new workflow.", "draft_workflow", "text"),
})
_SAVE = [{"use": "ask_user", "what": "show the new piece as it stands under THE DRAFT and ask: save it?"}, {"use": "save_piece"}]
_TRY = {"loop": [{"use": "describe_tool", "what": "put right what the last try showed. The tool: {what}"}, {"use": "try_tool"}], "until": "passed", "max": 3,
        "detour": [{"use": "search_web", "what": "how this program is called from the command line, with examples: {what}"}]}
BUILT_IN["make_tool"] = _flow("Make a new tool for the app itself from a program that is on this PC (its command line), tried and saved as a piece.", "text", [
    {"use": "run_script", "what": "show how the program is called (its own help, like --help or /?), to make a tool for: {what}"},
    {"use": "describe_tool", "what": "{what}"}, {"use": "try_tool"}, _TRY, *_SAVE])
BUILT_IN["make_tool_from_script"] = _flow("Make a new tool for the app itself by writing a small Python script, tried and saved as a piece.", "text", [
    {"use": "plan_work", "what": "a small Python script (standard library, values from the command line, prints what it did) for: {what}"},
    {"use": "write_file", "what": "the script for: {what}"}, {"use": "describe_tool", "what": "{what}"}, {"use": "try_tool"}, _TRY, *_SAVE])
BUILT_IN["start_project"] = _flow("Start a project that goes on over several chats: a goal and a list of steps the app keeps and ticks.", "text", [
    {"loop": [{"use": "draft_project"}, {"use": "ask_user", "what": "show the project as it stands under THE DRAFT and ask: start it like this, or what should change?"}], "until": "yes", "max": 4},
    {"use": "save_project"}])
BUILT_IN["learn_tools"] = _flow("Get to know imported tools (an MCP server) once: what each command needs before and after it, tried for real.", "text", [
    {"use": "search_web", "what": "how the tools named here are used in practice: the order of the commands, what must be open or loaded first, common errors and time limits: {what}"},
    {"use": "propose_knowhow"}, {"use": "ask_user", "what": "show the list under THE DRAFT and ask: may the app try exactly these calls now?"}, {"use": "try_knowhow"}])
BUILT_IN["make_workflow"] = _flow("Make a new workflow for the app itself (or change one): pieces in a row, saved to use again.", "text", [
    {"loop": [{"use": "draft_workflow"}, {"use": "ask_user", "what": "show the workflow as it stands under THE DRAFT and ask: save it like this, or what should change?"}], "until": "yes", "max": 4},
    {"use": "save_piece"}])
# whole jobs as pieces: what each gives
JOB_OUT = {"fix": "changed", "feature": "changed", "change": "changed", "operate": "output", "analyze": "table", "answer": "text", "investigate": "places",
           "create": "file", "research": "facts", "advise": "choice", "communicate": "text", "transform": "file", "app": "reply"}


def _job_card(name: str) -> dict:
    return {"name": f"{name}_job", "about": "Whole job: " + jobs.JOBS[name]["about"], "in": {"what": WHAT}, "out": JOB_OUT[name], "do": {"job": name}, "by": "app", "version": 1}


def _folder(base) -> Path:
    return Path(base) / "config" / "pieces"


def own(base) -> dict[str, dict]:
    out = {}
    for path in sorted(_folder(base).glob("*.json")) if base and _folder(base).is_dir() else []:
        try:
            card = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(card, dict) and not problems(card, None) and card.get("name") == path.stem:
            out[path.stem] = card
    return out


def all_cards(base=None) -> dict[str, dict]:
    """Every piece by name. An own card of the same name replaces a built-in one."""
    out = {name: dict(card, name=name, by="app", version=1) for name, card in BUILT_IN.items()}
    out.update({f"{name}_job": _job_card(name) for name in JOB_OUT})
    if base:
        from . import auto
        out.update({n: c for n, c in auto.pieces(base).items() if n not in out})
    out.update(own(base))
    return out


def problems(card: dict, cards: dict | None) -> list[str]:
    """What is wrong with a card, in plain words. cards: the other pieces, to look inside a workflow (None = not checked)."""
    bad = []
    if not isinstance(card, dict):
        return ["a card is a set of fields"]
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", str(card.get("name") or "")):
        bad.append("name: 3 to 40 small letters, digits or _ (like convert_audio)")
    if len(str(card.get("about") or "")) < 10:
        bad.append("about: say in one line what it does")
    slots = card.get("in") if isinstance(card.get("in"), dict) else {}
    for slot, spec in slots.items():
        if not isinstance(spec, dict) or spec.get("type") not in TYPES:
            bad.append(f"input {slot}: type must be one of " + ", ".join(TYPES))
    if card.get("out") not in TYPES:
        bad.append("out: what it gives must be one of " + ", ".join(TYPES))
    if card.get("fail", "next") not in FAILS:
        bad.append("fail: one of " + ", ".join(FAILS))
    do = card.get("do") if isinstance(card.get("do"), dict) else {}
    how = [k for k in ("step", "app", "job", "tool", "chain") if k in do]
    if len(how) != 1:
        return bad + ["do: exactly one of step, app, job, tool, chain"]
    if how[0] == "step":
        if do["step"] not in kinds.KINDS:
            bad.append("do.step: one of " + ", ".join(kinds.KINDS))
        for blank in re.findall(r"\{(\w+)\}", re.sub(r"\{\{.*?\}\}", "", str(do.get("title") or ""))):
            if blank not in slots:
                bad.append(f"the title uses {{{blank}}}, which is not an input")
    elif how[0] == "app" and do["app"] not in APP_STEPS:
        bad.append("do.app: one of " + ", ".join(APP_STEPS))
    elif how[0] == "job" and do["job"] not in JOB_OUT:
        bad.append("do.job: one of " + ", ".join(JOB_OUT))
    elif how[0] == "tool":
        from . import ways
        bad += ways.problems(do["tool"], slots)
    elif how[0] == "chain":
        if not isinstance(do["chain"], list) or not do["chain"]:
            bad.append("do.chain: at least one piece")
        elif cards is not None:
            from . import chain
            if card.get("name") in chain.inside(do["chain"], cards):
                bad.append("a workflow cannot contain itself")
            else:
                bad += chain.check(do["chain"], cards)[1]
    return bad


def save(base, card: dict, by: str = "user") -> dict:
    """Checks and saves a card; the one it replaces is kept as an old version. Raises ValueError with everything that is wrong."""
    card = {k: v for k, v in dict(card).items() if k in ("name", "about", "in", "out", "do", "fail", "careful", "words", "out_ext")}
    card.setdefault("in", {})
    bad = problems(card, all_cards(base))
    if bad:
        raise ValueError("This piece is not right yet:\n- " + "\n- ".join(bad))
    folder, name = _folder(base), card["name"]
    old = own(base).get(name)
    card.update(by=by, version=max((int(c.get("version", 0)) for c in [*versions(base, name), *([old] if old else [])]), default=0) + 1, saved=time.strftime("%Y-%m-%d %H:%M"))
    folder.mkdir(parents=True, exist_ok=True)
    if old:
        (folder / "old").mkdir(exist_ok=True)
        (folder / "old" / f"{name}.{old['version']}.json").write_text(json.dumps(old, indent=1, ensure_ascii=False), encoding="utf-8")
    (folder / f"{name}.json").write_text(json.dumps(card, indent=1, ensure_ascii=False), encoding="utf-8")
    return card


def versions(base, name: str) -> list[dict]:
    rows = []
    for path in (_folder(base) / "old").glob(f"{name}.*.json"):
        try:
            rows.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return sorted(rows, key=lambda c: -int(c.get("version", 0)))


def roll_back(base, name: str, version: int) -> dict:
    card = next((c for c in versions(base, name) if int(c.get("version", 0)) == int(version)), None)
    if not card:
        raise ValueError(f"There is no version {version} of {name}.")
    return save(base, card, by=card.get("by", "user"))


def remove(base, name: str) -> None:
    """The own card goes to the old versions; a built-in piece of the same name counts again. Refused while a workflow uses it."""
    card = own(base).get(name)
    if not card:
        raise ValueError(f"{name} is not one of your own pieces.")
    if name not in BUILT_IN and not (name.endswith("_job") and name[:-4] in JOB_OUT):
        users = [n for n, c in own(base).items() if n != name and any(p.get("use") == name for p in (c["do"].get("chain") or []))]
        if users:
            raise ValueError(f"{name} is used by: {', '.join(users)}. Change those first.")
    folder = _folder(base)
    (folder / "old").mkdir(exist_ok=True)
    (folder / f"{name}.json").replace(folder / "old" / f"{name}.{card['version']}.json")
