"""Advanced memory: write a fresh, small prompt for every model call.

Keeps the rules, the last few exchanges, the newest tool steps, and a memory block (where we are,
what failed, what is relevant). Everything older is a one-line reminder. Nothing is deleted."""
from __future__ import annotations

import json

from agent_memory import db, memory

from . import longmemory, memo

MARK = "__NOTE__"
TOOLS_MARK = "\n\n[Tools already run in that reply]"
KEEP_TURNS = 5          # earlier user/assistant exchanges
KEEP_STEPS = 4          # newest tool steps of this reply
TURN_CHARS = 1500
OLD_CHARS = 600


def _short(text, limit: int) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[:limit] + " [cut]"


def _history(messages: list) -> list:
    out = [{"role": m["role"], "content": _short(str(m.get("content", "")).split(TOOLS_MARK)[0], TURN_CHARS)}
           for m in messages if m["role"] in ("user", "assistant") and not m.get("tool_calls")
           and not str(m.get("content", "")).startswith("[check]")]
    out = out[-KEEP_TURNS * 2:]
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def _groups(steps: list) -> list[list]:
    """A tool request and its results, or a reply and the reminder after it."""
    out: list[list] = []
    for m in steps:
        if out and (m["role"] == "tool" or (m["role"] == "user" and not out[-1][0].get("tool_calls"))):
            out[-1].append(m)
        else:
            out.append([m])
    return out


def _names(group: list) -> list[str]:
    return [c["function"]["name"] for c in group[0].get("tool_calls") or []]


def _line(group: list) -> list[str]:
    results = {m.get("tool_call_id"): str(m.get("content", "")) for m in group[1:]}
    lines = []
    for call in group[0].get("tool_calls") or []:
        try:
            args = json.loads(call["function"].get("arguments") or "{}")
            what = args.get("path") or args.get("command") or args.get("query") or args.get("url") or ""
        except (ValueError, AttributeError):
            what = ""
        bad = results.get(call["id"], "").startswith("ERROR")
        lines.append(f"- {call['function']['name']} {_short(what, 100)}: {'FAILED' if bad else 'ok'}")
    return lines


def _steps(steps: list, new_chars: int) -> tuple[list, list[str]]:
    """(messages to send, one-line reminders of the older steps)."""
    groups = _groups(steps)
    tools = [g for g in groups if g[0].get("tool_calls")]
    # steps of a finished task are over: only the newest group is still needed in full
    finished = max((i for i, g in enumerate(tools) if "finish_task" in _names(g)), default=-1)
    live = tools[max(finished, 0):][-KEEP_STEPS:]
    older = [line for g in tools if g not in live for line in _line(g)]
    out = []
    for group in groups:
        if group[0].get("tool_calls"):
            if group not in live:
                continue
            limit = new_chars if group is live[-1] else OLD_CHARS
            out.append(group[0])
            out += [dict(m, content=_short(m.get("content"), limit)) for m in group[1:]]
        elif group is groups[-1]:            # the latest reminder only
            out += group
    return out, older[-20:]


def _relevant(job, query: str, skip: str, limit: int = 6) -> list[str]:
    """Saved memories that share words with the request or the current task."""
    wanted = memo.words(query)
    if not wanted:
        return []
    project = memo.open_db(job.file)
    found = memory.memory_search(" ".join(sorted(wanted)), project_id=project, limit=40)
    scored = [(len(wanted & memo.words(m["value"])), m["id"], m["value"]) for m in found]
    return [v for s, _i, v in sorted(scored, reverse=True) if s and v not in skip][:limit]


def _events(job, only_errors: bool, limit: int) -> list[str]:
    memo.open_db(job.file)
    with db.conn() as c:
        rows = c.execute("SELECT summary FROM events WHERE goal_id=? AND event_type " +
                         ("= 'error' AND archived_at IS NULL" if only_errors else "IN ('tool_result','error')") +
                         " ORDER BY id DESC LIMIT ?", (job.goal_id, limit)).fetchall()
    return ["- " + r["summary"] for r in reversed(rows)]


def block(job, request: str, older: list[str], system: str, mid_reply: bool) -> str:
    """The memory block that goes under the user's message."""
    state = job.state()
    rows = state["tasks"]
    left = [t for t in rows if t["status"] != "done"]
    same_job = job.carry_on() or request == job.title
    parts = ["(Added by the app from memory. The user did not type this.)"]
    if rows:
        parts.append(job.plan_text())
        now = next((t["title"] for t in rows if t["status"] == "active"), "")
        after = next((t["title"] for t in left if t["title"] != now), "")
        if now:
            parts.append(f"You are on: {now}\nAfter that: {after or 'report to the user'}")
            parts.append("Do the current task, call finish_task, and go straight on until all are done."
                         if same_job or mid_reply else
                         "This job is still open. Deal with the user's new message first.")
    else:
        parts.append(f"Goal: {job.title}")
        if job.wants_list():
            parts.append("This looks like several steps: call make_tasks first.")
    if older:
        parts.append("Already done in this reply (do not repeat):\n" + "\n".join(older))
    elif job.carry_on() and not mid_reply:
        earlier = _events(job, False, 8)
        if earlier:
            parts.append("Done in earlier replies:\n" + "\n".join(earlier))
    failed = _events(job, True, 3)
    if failed:
        parts.append("Failed on this job (change something before retrying):\n" + "\n".join(failed))
    active = next((t["title"] for t in rows if t["status"] == "active"), "")
    parts += longmemory.extra(job)
    found = _relevant(job, f"{request} {job.title} {active}", system)
    if found:
        parts.append("Saved memories that may apply (ignore any that do not):\n" + "\n".join("- " + x for x in found))
    return "\n\n".join(parts)


def build(job, messages: list) -> list:
    """A new list for this one model call. The full history passed in is not changed."""
    at = next((i for i in range(len(messages) - 1, -1, -1) if messages[i]["role"] == "user"
               and not str(messages[i].get("content", "")).startswith("[check]")), None)
    if at is None or job.goal_id is None:
        return list(messages)
    system = [m for m in messages[:at] if m["role"] == "system"][:1]
    request = str(messages[at].get("content", "")).split(f"\n{MARK}")[0]
    ctx = getattr(job, "ctx", None) or 16000
    steps, older = _steps(messages[at + 1:], min(max(ctx // 2, 2000), 12000))
    note = block(job, request, older, system[0]["content"] if system else "", bool(steps or older))
    user = dict(messages[at], content=f"{request}\n{MARK} {note}")
    return system + _history(messages[:at]) + [user] + steps
