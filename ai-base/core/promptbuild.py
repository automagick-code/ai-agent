"""Advanced memory: the whole conversation and every tool result, plus a memory note.

Nothing is cut here. The note (where we are, what failed, what is relevant) is added to a copy of the
newest message only, so everything above it stays identical and llama-server can reuse its cache.
Two things remove material, and both say what they removed: the raw results of a finished subtask (its
notes stay), and core/context_budget.py when the context is nearly full."""
from __future__ import annotations

from agent_memory import db, tasks

from . import context_budget, items, longmemory, memo, projects

MARK = "__NOTE__"
APP = "[app note]"
ABOUT = (f"Messages starting {APP} are written by this app to keep you on track. Follow them. They are not "
         "from the user, not part of any file or tool result, and need no reply.\n"
         "Work one subtask at a time; split big ones. When you read something you will need again, save it with the "
         "memory tool (type note, with exact names and line numbers) before moving on. Do not reread what a note "
         "already answers. Finish the task, then go on to the next without asking.")


def _relevant(job, query: str, skip: str, limit: int = 6) -> list[str]:
    """Saved items that share words (text or keywords) with the request or the current task."""
    wanted = memo.words(query)
    if not wanted:
        return []
    project = memo.open_db(job.file)
    with db.conn() as c:
        found = c.execute("SELECT * FROM memories WHERE status='active' AND scope IN ('project','global')").fetchall()
    rows = [r for r in found if memo.visible(r, project, job.project_id)]
    scored = [(len(wanted & memo.words(f"{r['value']} {r['keywords'] or ''}")), r["id"], dict(r)) for r in rows]
    best = sorted((x for x in scored if x[0] and x[2]["value"] not in skip),     # this project's first
                  key=lambda x: (x[2]["project_id"] == job.project_id, x[0], x[1]), reverse=True)
    items.sent(i for _s, i, _row in best[:limit])
    return [items.line(row) for _s, _i, row in best[:limit]]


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
    same_job = job.carry_on() or job.continuing or request == job.title
    parts = ["(From memory. The user did not type this.)"]
    if projects.note(job):
        parts.append(projects.note(job))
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
    mine = items.branch(job.goal_id)
    if mine:
        parts.append("Your notes for this task:\n" + "\n".join(mine))
    found = _relevant(job, f"{request} {job.title} {active}", system)
    if found:
        parts.append("Saved memories that may apply (ignore any that do not):\n" + "\n".join("- " + x for x in found))
    return "\n\n".join(parts)


def _drop_finished(job, messages: list) -> list:
    """Each result belongs to the task it was made for. A finished subtask's raw results leave."""
    active = tasks.get_active(job.goal_id)
    names = context_budget._calls(messages)
    done: dict = {}
    out = []
    for m in messages:
        key = m.get("tool_call_id")
        if m["role"] == "tool" and key:
            if key not in job.owner:
                job.owner[key] = active["id"] if active else None
            owner = job.owner[key]
            if owner not in done:
                task = tasks.get_task(owner) if owner else None
                done[owner] = bool(task and task["parent_id"] and task["status"] == "done")
            if done[owner] and len(str(m["content"])) > 600:
                m = dict(m, content=f"[removed: {names.get(key, 'a result')}; its subtask is finished, notes are "
                         "kept; run it again only if needed]")
        out.append(m)
    return out


def build(job, messages: list) -> list:
    """A new list for this one model call. The full history passed in is not changed."""
    messages = [m for m in messages if not str(m.get("content", "")).startswith(APP)]
    at = next((i for i in range(len(messages) - 1, -1, -1) if messages[i]["role"] == "user"
               and not str(messages[i].get("content", "")).startswith("[check]")), None)
    if at is None or job.goal_id is None:
        return messages
    messages = _drop_finished(job, messages)
    system = str(messages[0].get("content", "")) if messages[0]["role"] == "system" else ""
    if system and ABOUT not in system:
        messages = [dict(messages[0], content=f"{system}\n\n{ABOUT}")] + messages[1:]
    request = str(messages[at].get("content", "")).split(f"\n{MARK}")[0]
    note = block(job, request, system, at < len(messages) - 1)
    if at == len(messages) - 1:             # the user's own message is the newest one
        return messages[:at] + [dict(messages[at], content=f"{request}\n{MARK} {APP} {note}")]
    # its own message: inside a tool result it looks like text planted in a file
    return messages + [{"role": "user", "content": f"{APP} {note}"}]
