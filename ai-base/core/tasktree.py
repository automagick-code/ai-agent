"""The task tree of one goal: numbering, closing, picking what is next, and listing goals."""
from __future__ import annotations

from agent_memory import db, tasks


def rows(goal_id: int) -> list[dict]:
    """Every task in reading order (parents before children)."""
    with db.conn() as c:
        found = c.execute("SELECT id, parent_id, title, status, result_summary FROM tasks WHERE goal_id=? "
                          "ORDER BY priority DESC, id", (goal_id,)).fetchall()
    children: dict = {}
    for r in found:
        children.setdefault(r["parent_id"], []).append(r)
    out: list[dict] = []

    def walk(parent, prefix: str, depth: int) -> None:
        for n, r in enumerate(children.get(parent, []), 1):
            num = f"{prefix}{n}"
            out.append({"id": r["id"], "parent": r["parent_id"], "num": num, "depth": depth, "title": r["title"],
                        "status": r["status"], "finding": r["result_summary"] or ""})
            walk(r["id"], num + ".", depth + 1)

    walk(None, "", 0)
    return out


def ids(goal_id: int, numbers) -> list[int]:
    """Task ids for numbers such as ["2", "3.1"] (a list or one text). Unknown ones are ignored."""
    if not numbers:
        return []
    if not isinstance(numbers, list):
        numbers = str(numbers).replace(",", " ").split()
    wanted = {str(n).strip().rstrip(".") for n in numbers}
    return [r["id"] for r in rows(goal_id) if r["num"] in wanted and r["status"] != "done"]


def closable(goal_id: int, active_id: int, also_done) -> list[int]:
    """The also_done tasks that may close: never one that still has open subtasks."""
    wanted = set(ids(goal_id, also_done)) - {active_id}
    everything = rows(goal_id)
    for r in reversed(everything):          # children first
        if r["id"] in wanted and any(c["parent"] == r["id"] and c["status"] != "done"
                                     and c["id"] not in wanted | {active_id} for c in everything):
            wanted.discard(r["id"])
    return [r["id"] for r in everything if r["id"] in wanted]


def close(task_id: int, finding: str) -> None:
    ts = db.now()
    with db.conn() as c:
        c.execute("UPDATE tasks SET status='done', result_summary=?, updated_at=?, completed_at=? WHERE id=?",
                  (finding or "done", ts, ts, task_id))


def advance(goal_id: int) -> None:
    """Make the first open task with no open subtasks the current one. A parent whose subtasks are
    all done becomes current again, so a side problem returns to where it started."""
    everything = rows(goal_id)
    waiting = {r["parent"] for r in everything if r["status"] != "done"}
    for r in everything:
        if r["status"] != "done" and r["id"] not in waiting:
            tasks.set_active(r["id"])
            return


def goals(limit: int = 30) -> list[dict]:
    """Saved goals that have a task list, newest first."""
    with db.conn() as c:
        found = c.execute("SELECT id, title, project_id FROM goals WHERE id IN (SELECT goal_id FROM tasks) "
                          "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for g in found:
        steps = rows(g["id"])
        out.append({"id": g["id"], "project_id": g["project_id"], "title": g["title"][:200], "tasks": steps,
                    "open": sum(s["status"] != "done" for s in steps)})
    return out
