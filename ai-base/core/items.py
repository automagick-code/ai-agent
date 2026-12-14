"""The data item: what the model saves, updates and drops with its `memory` tool."""
from __future__ import annotations

from pathlib import Path

from agent_memory import db, memory, tasks

from . import memo, projects

KIND = {"note": "file_reference", "fact": "project_fact", "tool": "tool_fact", "lesson": "lesson",
        "preference": "preference", "rule": "constraint"}
NAME = {v: k for k, v in KIND.items()}
KEEPS = ("task", "parent", "goal", "project", "always")


def _words(value) -> str:
    if isinstance(value, str):
        value = value.replace(",", " ").split()
    return " ".join(str(w).strip() for w in value or [] if str(w).strip())[:200]


def _place(keep: str, goal_id) -> tuple[str, dict]:
    """(scope, ids) for how long an item is kept. Without a task list, short ones go to the project."""
    active = tasks.get_active(goal_id) if goal_id else None
    if keep in ("task", "parent") and active:
        task_id = active["id"] if keep == "task" else active["parent_id"]
        if task_id:
            return "task", {"task_id": task_id, "goal_id": goal_id}
        return "goal", {"goal_id": goal_id}
    if keep in ("task", "parent", "goal") and goal_id:
        return "goal", {"goal_id": goal_id}
    return ("global" if keep == "always" else "project"), {}


def apply(base: Path, args: dict, goal_id=None) -> str:
    """One call of the memory tool. Text is never rejected for length."""
    project = memo.open_db(base)
    mine = projects.of_goal(goal_id)     # what is saved during a job belongs to the job's project
    project = mine["id"] if mine else project
    action = str(args.get("op") or "add").lower()
    text = str(args.get("text") or "").strip()
    old = None
    if action in ("update", "drop"):
        number = str(args.get("id") or "").lstrip("#")
        old = memory.memory_get(int(number)) if number.isdigit() else None
        if not old or old["status"] != "active":
            raise ValueError(f"There is no saved item #{number}. Use the number shown in front of the item.")
    if action == "drop":
        memory.memory_archive(old["id"])
        return f"Dropped #{old['id']}."
    kind_name = str(args.get("type") or (NAME.get(old["kind"]) if old else "note")).lower()
    kind = KIND.get(kind_name, "file_reference")
    tool = str(args.get("tool") or (old or {}).get("tool") or "").strip()
    text = text or (old["value"] if old else "")
    if not text:
        raise ValueError("Give the text to save.")
    if kind == "tool_fact" and tool and not text.startswith(tool + ":"):
        text = f"{tool}: {text}"
    keywords = _words(args.get("keywords")) or (old or {}).get("keywords") or ""
    source = str(args.get("source") or (old or {}).get("source") or "")[:200]
    if old:
        with db.conn() as c:      # keep the old wording as a replaced copy; the number stays the same
            c.execute("INSERT INTO memories (kind, key, value, scope, project_id, goal_id, task_id, source, "
                      "keywords, tool, status, created_at, updated_at) SELECT kind, key, value, scope, project_id, "
                      "goal_id, task_id, source, keywords, tool, 'superseded', created_at, ? FROM memories WHERE id=?",
                      (db.now(), old["id"]))
            c.execute("UPDATE memories SET kind=?, key=?, value=?, source=?, keywords=?, tool=?, updated_at=? "
                      "WHERE id=?", (kind, text[:200], text, source, keywords, tool, db.now(), old["id"]))
            if args.get("keep") in KEEPS:
                scope, ids = _place(args["keep"], goal_id)
                c.execute("UPDATE memories SET scope=?, goal_id=?, task_id=?, project_id=? WHERE id=?",
                          (scope, ids.get("goal_id"), ids.get("task_id"), project, old["id"]))
        return f"Updated #{old['id']}."
    default = "task" if kind == "file_reference" else "always" if kind in ("preference", "constraint") else "project"
    keep = args.get("keep") if args.get("keep") in KEEPS else default
    scope, ids = _place(keep, goal_id)
    saved = memory.memory_write(kind, text[:200], text, scope=scope, project_id=project, **ids)
    with db.conn() as c:
        c.execute("UPDATE memories SET keywords=?, tool=?, source=? WHERE id=?", (keywords, tool, source, saved["id"]))
    return f"{'Already saved as' if saved['action'] == 'duplicate' else 'Saved as'} #{saved['id']}."


def line(row: dict) -> str:
    where = f" ({row['source']})" if row.get("source") and row["source"] != "agent" else ""
    return f"#{row['id']} [{NAME.get(row['kind'], row['kind'])}] {row['value']}{where}"


def sent(ids) -> None:
    """Remember when each item last went to the model (shown on the Memory page)."""
    ids = list(ids)
    if ids:
        with db.conn() as c:
            c.execute(f"UPDATE memories SET last_accessed_at=? WHERE id IN ({','.join('?' * len(ids))})",
                      [db.now(), *ids])


def branch(goal_id) -> list[str]:
    """Items saved for this goal, or for the current task and the tasks above it."""
    ids, task = [], tasks.get_active(goal_id)
    while task:
        ids.append(task["id"])
        task = tasks.get_task(task["parent_id"]) if task["parent_id"] else None
    marks = ",".join("?" * len(ids)) or "NULL"
    with db.conn() as c:
        rows = c.execute("SELECT * FROM memories WHERE status='active' AND ((scope='goal' AND goal_id=?) OR "
                         f"(scope='task' AND task_id IN ({marks}))) ORDER BY id", [goal_id, *ids]).fetchall()
    sent(r["id"] for r in rows)
    return [line(dict(r)) for r in rows]
