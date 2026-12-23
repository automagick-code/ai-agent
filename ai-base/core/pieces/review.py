"""The review step (user 12-22 18:22): before work starts the app shows the filled-in sentences, and the user says yes or what is wrong. No model is in between:
the app writes the text and reads the answer. Then every sentence becomes the pieces that already run (cards.py).

What the app can not do yet (a timer, clicking on the screen, web pages behind a login) is said here, not found out halfway."""
from __future__ import annotations

import re

from core.loops import job as loops
from core.pieces import madlib, walk

CANNOT = {"keep_watch": "doing something by itself at set times (the app has no timer yet)",
          "a web page in the browser": "filling in or clicking on a web page (not built yet)",
          "clicking and typing on the screen": "clicking and typing in a program (not built yet)"}
CODE, SHOWN = ("program or script",), ("web page", "document", "table or list", "message or letter")


def limits() -> list[str]:
    """For the model, before it plans (user 12-22 20:11: it should be told ahead what can be done)."""
    return list(dict.fromkeys(CANNOT.values()))


def cannot(row: dict) -> str:
    """"" or what this sentence needs that the app does not have."""
    return CANNOT.get(row["set"], "") or (CANNOT.get(str(row.get("with_kind")), "") if row["set"] == "run" else "")


def parts(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(what can run now, what is left from the first sentence on that can not)."""
    at = next((i for i, r in enumerate(rows) if cannot(r)), len(rows))
    return rows[:at], rows[at:]


def simple(rows: list[dict]) -> bool:
    """One question that only looks: not worth stopping for."""
    return len(rows) == 1 and rows[0]["set"] == "find_out" and rows[0].get("then") == "go on"


_FILE = re.compile(r"(?<![\w/\\:.~-])((?:[A-Za-z]:)?[\w./\\~-]*\w\.(?:md|txt))\b", re.I)


def one_job(rows: list[dict]) -> dict | None:
    """Find out > output as one row, when the plan is no more than that: a question, or a question and the document that is made of it. "file" = where it goes."""
    first = rows[0] if rows else {}
    if first.get("set") != "find_out" or first.get("then") != "go on" or first.get("each") or not loops.sources(first.get("look_in")):
        return None
    if len(rows) == 1:
        return dict(first)
    doc = rows[1]
    name = _FILE.search(f"{doc.get('where')} {doc.get('what')}")
    if len(rows) != 2 or doc["set"] != "make" or doc.get("job") != "make a new" or doc.get("kind") != "document" or doc.get("then") != "go on" or doc.get("each") or not name:
        return None
    return {**first, "give": "a long write-up", "file": name[1], "what": first["what"], "text": f"{doc['what']}. It is right when {doc.get('right_when')}"}


# ---------- what the user sees ----------
def text(wants: str, way: walk.Walk, small: bool = False) -> str:
    now, later = parts(way.plan)
    out = [f"**Is this what you want?** {wants}".strip(), ""]
    for i, r in enumerate(way.plan, 1):
        risky = way.risks(r)
        out.append(f"{i}. {madlib.say(r)}" + (f" **I ask you first: it {' and '.join(risky)}.**" if risky else "") + (f" **I can't do this one yet: {cannot(r)}.**" if cannot(r) else ""))
        if small:
            out += [f"   - {s}" for s in way.steps(r)]
    if way.rules:
        out += ["", "Your rules for the whole job: " + "; ".join(f"\"{r}\"" for r in way.rules)]
    if later and now:
        out += ["", f"With your yes I do {'step 1' if len(now) == 1 else f'steps 1 to {len(now)}'} and stop there."]
    out += ["", "Say **yes** to start, **steps** to see every small step, or tell me what is wrong." if now else "There is nothing in it that I can do yet. Tell me if you want it another way."]
    return "\n".join(out)


# ---------- the sentence -> pieces that run ----------
def _yes(row: dict, way: walk.Walk) -> dict:
    shown = next((s.split("Shown: ", 1)[1] for s in way.steps(row) if s.startswith("ASK: may") and "Shown: " in s), "what exactly it does")
    if walk.show_first(way.rules):
        shown = "the finished thing itself, and " + shown
    return {"use": "ask_user", "what": f"May I do this now: {row['what']}? Show them first: {shown}"[:330], "guard": True}


def pieces(row: dict, way: walk.Walk) -> list[dict]:
    """One sentence as rows for the piece engine."""
    name, what, out = row["set"], str(row.get("what") or "").strip().rstrip("."), []
    use = lambda piece, words=what: {"use": piece, "what": words}   # noqa: E731
    yes = [_yes(row, way)] if way.risks(row) else []
    if name == "find_out" and loops.sources(row.get("look_in")):      # the loop does all of it (core/loops)
        out.append({"use": "find_out", "what": what, "fill": {"look_in": "|".join(row["look_in"]), "depth": row.get("depth") or "quick", "give": row.get("give") or ""}})
    elif name == "find_out":                          # the state of the PC, a device: still the older way
        where = set(row.get("look_in") or [])
        if where & {"files and folders", "code", "a log or a program's output"}:
            out.append(use("find_in_files"))
        out.append(use("run_script", f"harmless commands that only show things and change nothing, to see: {what}"))
        if "the web" in where:
            out += [use("search_web"), use("check_facts")] if row.get("depth") == "thorough" else [use("search_web")]
        give = row.get("give")
        out.append(use("choose", f"compare the options for this and recommend one, with what speaks against it: {what}") if give == "a comparison with a recommendation"
                   else use("write_file", f"a full write-up with the sources: {what}") if give == "a long write-up" else use("explain", f"{'the list' if give == 'a list' else 'the answer'}: {what}"))
    elif name == "plan":
        out.append(use("plan_work", f"{what}. Leave out: {row.get('limits')}"))
    elif name == "get_ready":
        out += [use("run_script", f"look whether it is on this PC already (only look): {what}"), use("search_web", f"the official download of {what}, its size and what it needs"), *yes,
                use("run_script", f"install {what} (nothing to do when it was there already)"), use("run_script", f"start {what} once to see that it works, then read its own help text")]
    elif name == "make":
        full = f"{what}, in {row.get('where')}. Right when {row.get('right_when')}"
        kind, job = row.get("kind"), row.get("job")
        if kind in CODE:
            out += [*yes, use("fix_job" if job == "repair the" else "build_and_test", full)]
        elif job != "make a new":
            out += [use("find_in_files", f"the thing to change as it is now: {what}"), *yes, use("change_files", full)]
        elif kind == "message or letter":
            out.append(use("draft", full))
        elif kind in SHOWN:
            out += [*yes, use("write_file", full), {"use": "check_file"}]
        else:
            out += [*yes, use("run_script", f"make it with a program that is here: {full}")]
    elif name == "run":
        with_it = f"with {row.get('with_what')}: {what}"
        if row.get("changes") in ("changes or moves files", "deletes something", "changes a setting or a device"):
            out.append(use("run_script", f"only look, change nothing: what it is now, exactly what would be touched and how much: {what}"))
        out += [*yes, use("run_script", with_it + (". First on ONE small thing, look at the result, then the rest" if row.get("how_many") == "many things" else "")),
                use("run_script", f"only look: did it come out right: {what}")]
    if row.get("then") == "let me pick":
        out.append({"use": "ask_user", "what": f"Show what was found, with the recommendation, and ask which one they pick: {what}"[:330]})
    elif row.get("then") == "ask me before going on":
        out.append({"use": "ask_user", "what": f"Show the result and ask whether to go on: {what}"[:330], "guard": True})
    return out


def chain(rows: list[dict], way: walk.Walk) -> list[dict]:
    """All sentences in a row. Neighbours with the same "each" are repeated together."""
    out, i = [], 0
    while i < len(rows):
        each = str(rows[i].get("each") or "").strip()
        group = [rows[i]]
        while each and i + len(group) < len(rows) and str(rows[i + len(group)].get("each") or "").strip() == each:
            group.append(rows[i + len(group)])
        made = [p for r in group for p in pieces(r, way)]
        if each:
            made = [{**p, **({"what": f"{p['what']} (this time for: {{item}})"} if p.get("what") else {})} for p in made]
            out += [{"use": "list_parts", "what": f"the things this is done for: {each}"}, {"each": made, "max": 10}]
        else:
            out += made
        i += len(group)
    return out
