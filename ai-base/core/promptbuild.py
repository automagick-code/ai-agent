"""Advanced memory: the whole conversation and every tool result, plus a memory note.

Nothing is cut here. The note (where we are, what failed, what is relevant) is added to a copy of the
newest message only, so everything above it stays identical and llama-server can reuse its cache.
core/context_budget.py is the only thing that removes material, when the context is nearly full."""
from __future__ import annotations

from agent_memory import db, memory

from . import longmemory, memo

MARK = "__NOTE__"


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


def block(job, request: str, system: str, mid_reply: bool) -> str:
    """The memory note that goes under the newest message."""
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
    if job.carry_on() and not mid_reply:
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
    system = next((str(m.get("content", "")) for m in messages if m["role"] == "system"), "")
    request = str(messages[at].get("content", "")).split(f"\n{MARK}")[0]
    note = block(job, request, system, at < len(messages) - 1)
    newest = dict(messages[-1], content=f"{str(messages[-1].get('content') or '').split(chr(10) + MARK)[0]}\n{MARK} {note}")
    return messages[:-1] + [newest]
