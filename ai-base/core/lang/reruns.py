"""What saved@v1 needs to know while a workflow runs again: may this step run, what is different in his folder since it last went right, what a repair did beside the step itself."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import blanks, peek, saving, signs, tools
from .engine import OUTCOMES

SHOWN = 60


def mark(files: dict[str, Path], name: str) -> str:
    """This very state of a file; "" = it is not there."""
    try:
        st = (files.get(name) or Path(name)).stat()
        return f"{name}|{st.st_size}|{st.st_mtime_ns}"
    except OSError:
        return ""


def sign(step: dict) -> str:
    """Exactly this step, with its blanks: his "always" holds for no other call."""
    return hashlib.sha1(json.dumps([step["piece"], step["args"]], sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def permission(s, step: dict, inputs: dict, always, ask) -> str:
    """USE A TOOL asks him by itself when the settings want it. Here he gets one more answer, "always": it is kept for this step of this workflow, and only where the settings say "ask"; what they forbid he is asked each time.
    The answer is put where USE A TOOL looks for it, for exactly this call: it uses it up there, so nobody asks twice and no yes counts for another call. -> where it lies ("" = he was not asked)"""
    from .pieces.use_tool import v1, v2
    card = s.job.box.card(saving.tool_of(step)) if s.job.box is not None else None
    if not card:
        return ""
    may = True
    inputs = s.job.box.typed(card, inputs)[0]
    try:
        asks = s.job.box.gate(card, inputs)
        if asks is None:
            return ""
        question = f"{asks.get('summary') or 'May I do this?'}\n{asks.get('detail') or ''}".strip()
    except tools.NotRun as exc:
        if "never allowed" in str(exc):
            return ""
        name, real = s.job.box.as_call(card, inputs)
        may = False
        question = f"Your settings do not allow this by itself. May I do it, just this once?\n{v2.shown(str(real.get('command') or json.dumps(real, ensure_ascii=False, indent=1)))}\n({v1.for_user(exc)[:300]})"
    except ValueError:
        return ""
    exact = json.dumps([card["name"], inputs], sort_keys=True, ensure_ascii=False)
    key = s.key(question, exact)
    if may and sign(step) in always["is"]:
        s.job.d["answers"][key] = "yes"
        return key
    said = ask(question, ["yes", "no", "always"] if may else ["yes", "no"], exact)
    if re.match(r"^\W*(?:always|immer|every time)\b", said, re.I) and not v2.BUT.search(said):
        s.job.d["answers"][key] = "yes"
        if may:
            always["add"](sign(step))
    return key


# ---------- what is different ----------
def picture(files: dict[str, Path], steps: list[dict], values: dict) -> dict:
    """His folder in short: the names, and the first line of each file the steps speak of."""
    heads = {}
    for n in blanks.in_calls(files, [blanks.fill({k: v for k, v in s["args"].items()}, values) for s in steps if not s.get("each") and not re.search(r"text_", str(blanks.used(s["args"])))])[:12] if files else []:
        heads[n] = (peek.text(files[n]).splitlines() or [""])[0][:200]
    return {"files": list(files)[:400], "heads": heads}


def different(old: dict | None, files: dict[str, Path]) -> list[str]:
    if not old:
        return []
    was = set(old.get("files") or [])
    gone, new = [n for n in was if n not in files], [n for n in files if n not in was] if len(was) < 400 else []
    out = [f"- not there any more: {', '.join(sorted(gone)[:SHOWN])}"] if gone else []
    out += [f"- new: {', '.join(sorted(new)[:SHOWN])}"] if new else []
    for n, line in (old.get("heads") or {}).items():
        now = (peek.text(files[n]).splitlines() or [""])[0][:200] if n in files else line
        if now != line and re.search(r"[^\w\s]", line + now):
            out.append(f"- the first line of {n} was: {line!r}, now it is: {now!r}")
    return out


# ---------- reading a run of USE A TOOL ----------
def said(sub: dict, out: dict) -> str:
    """The words of the failure."""
    errors = ((sub.get("calls") or [{}])[0]).get("errors") or []
    return signs.last_words(tools.bare(str(errors[-1] if errors else out.get("why") or out.get("what") or f"it ended with: {OUTCOMES.get(out.get('is'), '')}")), 1500)


def unknown(sub: dict) -> bool:
    """Nobody can say whether it did its work: it was stopped in the middle, or still runs."""
    return ((sub.get("calls") or [{}])[0]).get("last") in ("silent", "question", "window", "stopped")


def remedies(sub: dict) -> list[dict]:
    """What FIX IT did first ("make the folder"), after which the step worked. As steps."""
    out, fixes = [], sub.get("fixes") or []
    useless = [f.get("did") for f in fixes if f.get("back") or f.get("said")]      # tried, and it still failed
    for number, fix in (sub.get("subs") or {}).items():
        if number.startswith("fix") and fix.get("first") and (fix.get("out") or {}).get("is") == "done" and fix.get("inputs") and fix["out"].get("did") not in useless:
            out.append({"what": str(fix.get("what") or "")[:300], "piece": "use_tool@v2", "args": {"tool": fix.get("new"), "inputs": dict(fix["inputs"])}})
    return out


def brings(first: dict, step: dict) -> bool:
    """What was done first makes a file the step reads (a copy, an export): it is needed each time, or the step would work with an old one without a word. A folder made or a program installed is needed once."""
    files = {w for w in saving.words_in(first["args"]) if re.search(r"\.\w{1,5}$", w)}
    return bool(files & {w for w in saving.words_in(step["args"]) if re.search(r"\.\w{1,5}$", w)}) and not saving.looks_only(first)


def told(steps: list[dict], states: dict, now: str) -> list[str]:
    """The whole workflow in lines, for the question what a step needs now."""
    say = {"done": "done", "skipped": "left out", "failed": "failed", "aside": "waits for the user"}
    return [f"{s['n']}. {s['what'][:200]}: {'THIS STEP FAILS' if s['n'] == now else say.get((states.get(s['n']) or {}).get('state'), 'comes later')}" for s in steps]


def exact(step: dict, values: dict) -> str:
    try:
        return json.dumps(blanks.fill(saving.inputs_of(step) or step["args"], values, tools.WINDOWS), ensure_ascii=False)[:1500]
    except blanks.Bad as exc:
        return str(exc)


def check(look: dict, root, result: str) -> str:
    """"" when one sees that the step did its work, else what is not so."""
    full = lambda p: Path(p) if Path(p).is_absolute() else Path(root or ".") / p   # noqa: E731
    if look.get("gone") and full(look["gone"]).exists():
        return f"it said ok, but {look['gone']} is still there"
    if look.get("file"):
        if not full(look["file"]).exists():
            return f"it said ok, but {look['file']} is not there"
        if full(look["file"]).is_file() and not full(look["file"]).stat().st_size and not look.get("empty"):
            return f"it said ok, but {look['file']} is empty"
    if look.get("has"):
        want = re.sub(r"\d+", lambda m: r"\d+", re.escape(look["has"]))
        if not re.search(want, result, re.I):
            return f"it said ok, but \"{look['has']}\" does not stand in what it said"
    return ""
