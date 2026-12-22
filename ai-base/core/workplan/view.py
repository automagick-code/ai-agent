"""Builds the prompt for one model call out of the full history. The history itself is never changed.

[fixed start] [what was said] [results of finished steps, where their raw material stood] [raw material of the open step] [the note]
A finished step's raw material leaves in one go and its place does not change again, so the server can reuse everything before it."""
from __future__ import annotations

import json

from .. import context_budget
from . import board, proof, rails, store

PUT_AWAY = "[put away to save space: {what}.{gist} look_again with call {n} shows it.]"


def _short_gist(text: str) -> str:
    return " ".join(str(text or "").split())[:200] + "..."


def numbered(history: list) -> list[tuple[int | None, dict]]:
    """Every message, tool answers with their call number (the n-th tool answer is call n)."""
    n, out = 0, []
    for m in history:
        if m.get("role") == "tool":
            n += 1
            out.append((n, m))
        else:
            out.append((None, m))
    return out


def raws(history: list) -> dict[int, str]:
    return {n: str(m.get("content") or "") for n, m in numbered(history) if n}


def _groups(history: list) -> list[dict]:
    """A tool request with its answers is one group; everything else stands alone."""
    out: list[dict] = []
    for n, m in numbered(history):
        if n and out and out[-1]["calls"] is not None:
            out[-1]["messages"].append(m)
            out[-1]["calls"].append(n)
        else:
            out.append({"messages": [m], "calls": [] if m.get("tool_calls") else None})
    return out


def _app(m: dict) -> bool:
    return m.get("role") == "user" and str(m.get("content", "")).startswith(("[check]", board.APP))


def build(history: list, chat: str, note: str, short=frozenset()) -> list:
    noted, groups = store.of_chat(chat), _groups(history)
    last_tool = max((i for i, g in enumerate(groups) if g["calls"]), default=-1)
    last_user = max((i for i, g in enumerate(groups) if g["messages"][0].get("role") == "user" and not _app(g["messages"][0])), default=-1)
    ids = {c["task_id"] for c in noted.values() if c["task_id"]}
    done = {s["id"]: s for goal in {c["goal_id"] for c in noted.values() if c["goal_id"]} for s in store.steps(goal) if s["done"] and s["id"] in ids}
    shown: set[int] = set()
    out: list[dict] = []
    def idle(m: dict) -> bool:                        # a refused call, or a report that had nothing to report
        text = str(m.get("content") or "")[:200]
        return m.get("role") == "tool" and (": NOT RUN]" in text.split("\n", 1)[0] or "Nothing is waiting for a report" in text or "Nothing to report" in text)
    last_good = max((i for i, g in enumerate(groups) if g["calls"] and any(not idle(m) for m in g["messages"][1:])), default=-1)
    before = None                                     # a call without a note belongs to the step of the call before it
    for i, g in enumerate(groups):
        first = g["messages"][0]
        if g["calls"] is None:
            follows = groups[i + 1]["messages"][0] if i + 1 < len(groups) else None
            passing = _app(first) or (first.get("role") == "assistant" and follows is not None and _app(follows))
            if passing and i < max(last_tool, last_user):
                continue                              # a reminder that did its work, and the text it was about
            if first.get("role") == "assistant" and not str(first.get("content") or "").strip():
                continue
            out.append(first)
            continue
        steps = []
        for n in g["calls"]:
            row = noted.get(n)
            if row:
                before = row["task_id"]
            steps.append(before if row or before not in done else None)     # a refused call after a closed step belongs to the open one
        for step in dict.fromkeys(steps):
            if step in done and step not in shown:
                shown.add(step)
                text = board.result(done[step], step in short)
                if text:
                    out.append({"role": "user", "content": text})
        if steps and all(s in done or (s is None and i < last_user) for s in steps):
            continue
        if i < last_good and all(idle(m) for m in g["messages"][1:]):
            continue                                  # done with: what still matters is in the note
        messages = []
        for m, n in zip(g["messages"], [None, *g["calls"]]):
            row = noted.get(n) if n else None
            if row and row.get("found") == "seen" and row["task_id"] not in done and not row["folded"]:
                pass                                  # 12-20 task: driver, step still open: the whole answer stays (it saw 300 chars of each page)
            elif row and row.get("found") == "seen" and row["task_id"] not in done:     # put away in the open step: say so (12-20 task 047)
                m = dict(m, content=PUT_AWAY.format(what=f"{row['tool']} {row['what']}".strip(), n=n,
                                                     gist=f" Its start: {_short_gist(row['kept'])}" if row.get("kept") else ""))
            elif row and row.get("kept") is not None:     # reported: only what was kept stays
                m = dict(m, content=f"[call {n} {row['tool']} {row['what']}: {rails.LABEL.get(row.get('found') or '', 'kept')}]\n{row['kept']}")
            elif row and row["folded"] and len(str(m.get("content") or "")) > 700:
                m = dict(m, content=PUT_AWAY.format(what=f"{row['tool']} {row['what']}".strip(), n=n, gist=f" It showed: {row['gist']}." if row["gist"] else ""))
            elif n and not row and i < last_user and len(str(m.get("content") or "")) > 700:
                m = dict(m, content=str(m["content"])[:300] + f"\n[older answer, shortened. look_again with call {n} shows it.]")
            messages.append(m)
        out += messages
    return out + ([{"role": "user", "content": note}] if note else [])


def too_big(history: list, chat: str, note: str, specs: list, limit: int, goal: int, current: list[dict], short=frozenset()) -> bool:
    """The open step alone fills too much: its oldest answers are put away, newest last. True when something was."""
    size = context_budget.estimate(build(history, chat, note, short), specs)
    if size <= limit:
        return False
    all_raw, numbers = raws(history), []
    for c in current[:-2]:                            # the newest two always stay readable
        if c["folded"]:
            continue
        length = len(json.dumps(all_raw.get(c["number"], "")))
        if length > 900:
            numbers.append(c["number"])
            size -= length // 3 - 150
        if size <= goal:
            break
    if numbers:
        store.fold(chat, numbers)
    return bool(numbers)
