"""Advanced memory: the whole conversation and every tool result, plus a memory note.

Nothing is cut here. The note (where we are, what failed, what is relevant) is added to a copy of the
newest message only, so everything above it stays identical and llama-server can reuse its cache.
Only at the cut point (longmode.fit_wrapper) is anything removed, and it says what it removed: first the raw
results of finished subtasks (their notes stay), then core/context_budget.py."""
from __future__ import annotations

from agent_memory import db, tasks

from . import context_budget, items, longmemory, memo, projects, recall, today

MARK = "__NOTE__"
APP = "[app note]"
ABOUT = (f"Messages starting {APP} are written by this app to keep you on track. Follow them. They are not "
         "from the user, not part of any file or tool result, and need no reply.\n"
         "Work one subtask at a time; split big ones. When you read something you will need again, save it with the "
         "memory tool (type note, with exact names and line numbers) before moving on. Do not reread what a note "
         "already answers. Finish the task, then go on to the next without asking.")


def _short(title: str) -> str:
    line = " ".join(str(title).split())
    return line if len(line) <= 200 else line[:200].rstrip() + "..."


def bench_running(job) -> bool:
    """A bench run is going (tasks/bench.py lock_in puts "bench_lock" in settings.json): no saved memories go in, so one run
    cannot learn the answer from an earlier one (12-19: "memory #138" told the model where the planted bug was)."""
    try:
        import json
        from pathlib import Path
        return "bench_lock" in json.loads((Path(job.file).parent / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def _driven(job) -> bool:
    """A job the app drives (it has workplan steps): it gets only EARLIER RESULTS (results.py), not the old memories (user 12-20)."""
    try:
        with db.conn() as c:
            return bool(c.execute("SELECT 1 FROM tasks t JOIN wp_steps s ON s.task_id=t.id WHERE t.goal_id=? LIMIT 1",
                                  (job.goal_id,)).fetchone())
    except Exception:
        return False


def _relevant(job, query: str, skip: str, limit: int = 10) -> list[str]:
    """The saved items that fit the request or the current task (see recall.py)."""
    if _driven(job):
        return []
    found = _results(job, query, "bench" if bench_running(job) else "")
    if bench_running(job):
        return found
    rows = recall.search(memo.open_db(job.file), query, job.project_id, skip=skip, limit=limit, chars=4000,
                         prefer=getattr(job, "prefer", ()))
    items.sent(r["id"] for r in rows)
    return found + [items.line(r) for r in rows]


def _results(job, query: str, scope: str) -> list[str]:
    """12-20 item 4: a plain chat (no job) sees the results of earlier jobs too, as the jobs do."""
    try:
        from .workplan import results
        cards = results.match(query, getattr(job, "project_id", None), scope)
        return ["EARLIER RESULT " + line.lstrip("- ") for line in results.shown(cards).split("\n- ") if line.strip()] if cards else []
    except Exception:
        return []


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
    parts = ["(From memory. The user did not type this.)", today.say(),
             "The whole chat so far, including long pastes and your earlier tool steps, is in the messages above. "
             "The Goal line below is only a short label, not all you have. If anything here does not fit the user's newest message, the message is right."]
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
        parts.append(f"Goal: {_short(job.title)}")
        if job.wants_list():
            parts.append("This looks like several steps: call make_tasks first.")
    if (job.carry_on() or job.continuing) and not mid_reply and len(job.title) > 200:
        parts.append("The goal in full:\n" + job.title[:6000])
    if job.carry_on() and not mid_reply:
        earlier = _events(job, False, 8)
        if earlier:
            parts.append("Done in earlier replies:\n" + "\n".join(earlier))
    if mid_reply:
        lately = _events(job, False, 8)
        if lately:
            parts.append("Your last steps (ok = it worked and was checked by the app; do not check it again, build on it):\n" + "\n".join(lately))
    active = next((t["title"] for t in rows if t["status"] == "active"), "")
    parts += longmemory.extra(job)
    memo.open_db(job.file)
    if getattr(job, "no_save", False):
        parts.append("The user said not to save memories for this: do not add or update any with the memory tool.")
    if getattr(job, "kit_note", ""):
        parts.append(job.kit_note)
    clashing = items.conflicts(job.project_id)
    if clashing:
        parts.append("Saved items that disagree. Do not pick one yourself: ask the user which is right, then drop "
                     "the wrong one.\n" + "\n".join(clashing[:3]))
    mine = items.branch(job.goal_id)
    if mine:
        parts.append("Your notes for this task:\n" + "\n".join(mine))
    found = _relevant(job, f"{request} {job.title} {active}", "\n".join([system, *mine]))
    if found:
        parts.append("Saved memories that may apply (ignore any that do not):\n" + "\n".join("- " + x for x in found))
    failed = _events(job, True, 3)
    if failed:
        parts.append("Failed on this job (change something before retrying):\n" + "\n".join(failed))
    return "\n\n".join(parts)


def drop_finished(job, messages: list) -> list:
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
    system = str(messages[0].get("content", "")) if messages[0]["role"] == "system" else ""
    if system and ABOUT not in system:
        messages = [dict(messages[0], content=f"{system}\n\n{ABOUT}")] + messages[1:]
    request = str(messages[at].get("content", "")).split(f"\n{MARK}")[0]
    kit = getattr(job, "kit", None)         # a toolkit that fits the work (see toolkit.py)
    job.kit_note, job.prefer = (kit.note(messages), kit.prefer(messages)) if kit else ("", ())
    note = block(job, request, system, at < len(messages) - 1)
    if at == len(messages) - 1:             # the user's own message is the newest one
        return messages[:at] + [dict(messages[at], content=f"{request}\n{MARK} {APP} {note}")]
    # its own message: inside a tool result it looks like text planted in a file
    return messages + [{"role": "user", "content": f"{APP} {note}"}]
