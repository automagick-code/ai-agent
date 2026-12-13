"""Long task's memory: where we left off, and findings from earlier work that fit the current task."""
from __future__ import annotations

from agent_memory import context, continuation, tasks

from . import memo


def checkpoint(job, name: str, args: dict, ok: bool) -> None:
    """Write down where we are after every step, before old steps can be dropped."""
    if job.goal_id is None:
        return
    active = tasks.get_active(job.goal_id)
    if not active:
        return
    last = continuation.continuation_latest(active["id"])
    files = list((last or {}).get("important_files") or []) if last and last.get("task_id") == active["id"] else []
    path = str(args.get("path") or "")
    if path and name in ("write_file", "edit_file") and path not in files:
        files = (files + [path])[-8:]
    detail = str(args.get("path") or args.get("command") or args.get("query") or args.get("url") or "")[:120]
    continuation.continuation_write(
        active["id"], active["title"], important_files=files,
        next_action=f"last step was {name} {detail} ({'ok' if ok else 'FAILED'}); carry on from there")

def extra(job) -> list:
    """Where we left off, plus findings from earlier work that match the current task."""
    active = tasks.get_active(job.goal_id)
    lines = []
    if active:
        built = context.build_context(goal_id=job.goal_id, task_id=active["id"], budget_tokens=800)["text"]
        lines += [part for part in built.split("\n\n") if part.startswith("=== WHERE")]
    topic = job.title + " " + (active["title"] if active else "")
    here = {f"{t['title']}: {t['finding']}" for t in job.state()["tasks"]}
    old = [m["value"] for m in memo.items(job.file, "project_fact") if m["value"] not in here]
    found = memo.related(old, topic, 3)
    if found:
        lines.append("Related from earlier work (may be out of date):\n" + "\n".join("- " + x for x in found))
    return lines
