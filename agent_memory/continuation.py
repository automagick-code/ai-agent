"""Continuation records — save and restore task state."""
import json
from agent_memory import db


def continuation_write(task_id: int, objective: str, completed=None,
                       important_files=None, next_action="", constraints=None,
                       open_questions=None) -> int:
    """Write a continuation record for a task. Returns the new row id.

    List fields are stored as JSON text.
    """
    completed_json = json.dumps(completed or []) if completed is not None else None
    files_json = json.dumps(important_files or []) if important_files is not None else None
    constraints_json = json.dumps(constraints or []) if constraints is not None else None
    questions_json = json.dumps(open_questions or []) if open_questions is not None else None

    ts = db.now()
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO continuations (task_id, objective, completed, important_files, "
            "next_action, constraints, open_questions, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (task_id, objective, completed_json, files_json, next_action,
             constraints_json, questions_json, ts),
        )
        return int(cur.lastrowid)


def continuation_latest(task_id: int):
    """Get the latest continuation for a task as decoded dict, or None.

    Falls back to nearest ancestor that has one.
    Returns dict with lists decoded from JSON, or None.
    """
    with db.conn() as c:
        # Walk up the tree: task → parent goal → parent project
        row = c.execute(
            "SELECT * FROM continuations WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
            (task_id,),
        ).fetchone()

        if row:
            return _decode(row)

        # Fall back to ancestor — find the goal this task belongs to
        parent_goal = c.execute(
            "SELECT goal_id FROM tasks WHERE id=?", (task_id,),
        ).fetchone()
        if parent_goal and parent_goal["goal_id"]:
            row = c.execute(
                "SELECT * FROM continuations WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
                (parent_goal["goal_id"],),
            ).fetchone()
            if row:
                return _decode(row)

        # Fall back to parent goal's parent project
        if parent_goal and parent_goal["goal_id"]:
            project = c.execute(
                "SELECT project_id FROM goals WHERE id=?", (parent_goal["goal_id"],),
            ).fetchone()
            if project and project["project_id"]:
                row = c.execute(
                    "SELECT * FROM continuations WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
                    (project["project_id"],),
                ).fetchone()
                if row:
                    return _decode(row)

        return None


def _decode(row):
    """Decode JSON list fields in a continuation row."""
    d = dict(row)
    for field in ("completed", "important_files", "constraints", "open_questions"):
        val = d.get(field)
        if val is not None:
            try:
                d[field] = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                d[field] = []
    return d
