"""Continuation records — save and restore task state."""
import json
from agent_memory import db


def continuation_write(task_id: int, objective: str, completed=None,
                       important_files=None, next_action="", constraints=None,
                       open_questions=None, goal_id=None) -> int:
    """Write a continuation record for a task. Returns the new row id.

    List fields are stored as JSON text.
    """
    completed_json = json.dumps(completed or []) if completed is not None else None
    files_json = json.dumps(important_files or []) if important_files is not None else None
    constraints_json = json.dumps(constraints or []) if constraints is not None else None
    questions_json = json.dumps(open_questions or []) if open_questions is not None else None

    ts = db.now()
    with db.conn() as c:
        if goal_id is None and task_id is not None:
            row = c.execute("SELECT goal_id FROM tasks WHERE id=?", (task_id,)).fetchone()
            goal_id = row["goal_id"] if row else None
        cur = c.execute(
            "INSERT INTO continuations (task_id, goal_id, objective, completed, important_files, "
            "next_action, constraints, open_questions, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (task_id, goal_id, objective, completed_json, files_json, next_action,
             constraints_json, questions_json, ts),
        )
        return int(cur.lastrowid)


def continuation_latest(task_id=None, goal_id=None):
    """The task's own latest record, else the latest one anywhere in the same goal. None if neither."""
    with db.conn() as c:
        if task_id is not None:
            row = c.execute("SELECT * FROM continuations WHERE task_id=? ORDER BY id DESC LIMIT 1", (task_id,)).fetchone()
            if row:
                return _decode(row)
            if goal_id is None:
                task = c.execute("SELECT goal_id FROM tasks WHERE id=?", (task_id,)).fetchone()
                goal_id = task["goal_id"] if task else None
        if goal_id is None:
            return None
        row = c.execute("SELECT * FROM continuations WHERE goal_id=? ORDER BY id DESC LIMIT 1", (goal_id,)).fetchone()
        return _decode(row) if row else None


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
