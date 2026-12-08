"""Events and eviction — log agent actions, classify, evict old noise."""
from agent_memory import db

EVENT_RULES = {
    "user_message": ("task_scoped", "task_lived"),
    "model_response": ("transient", "transient"),
    "tool_call": ("transient", "transient"),
    "tool_result": ("transient", "transient"),
    "file_read": ("transient", "transient"),
    "file_write": ("task_scoped", "task_lived"),
    "command_run": ("transient", "transient"),
    "error": ("task_scoped", "task_lived"),
    "decision": ("durable", "long_lived"),
    "task_update": ("task_scoped", "task_lived"),
    "plan_created": ("task_scoped", "task_lived"),
    "memory_write": ("durable", "long_lived"),
}

_CONTENT_MAX = 20000
_SUMMARY_MAX = 200


def log_event(event_type: str, content: str, project_id=None, goal_id=None,
              task_id=None, summary=None) -> int:
    """Log an event. Returns the new row id."""
    if event_type not in EVENT_RULES:
        raise ValueError(f"Unknown event type '{event_type}'")

    classification, retention = EVENT_RULES[event_type]
    content = content[:_CONTENT_MAX]
    if summary is None:
        summary = content.replace("\n", " ")[:_SUMMARY_MAX]
    ts = db.now()

    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO events (event_type, classification, retention_class, content, summary, "
            "project_id, goal_id, task_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (event_type, classification, retention, content, summary,
             project_id, goal_id, task_id, ts),
        )
        return int(cur.lastrowid)


def recent_events(task_id: int, limit=6, include_archived=False) -> list:
    """Get recent events for a task (newest first).

    Excludes archived rows unless include_archived=True.
    Returns dicts.
    """
    with db.conn() as c:
        if not include_archived:
            rows = c.execute(
                "SELECT * FROM events WHERE task_id=? AND archived_at IS NULL "
                "ORDER BY id DESC LIMIT ?",
                (task_id, limit),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM events WHERE task_id=? ORDER BY id DESC LIMIT ?",
                (task_id, limit),
            ).fetchall()
    return [dict(r) for r in rows]


def evict_transient(task_id: int, keep_last=5) -> int:
    """Archive all but the newest `keep_last` transient events of a task.

    Returns count of archived rows. Never deletes.
    """
    with db.conn() as c:
        # Get transient events ordered newest first
        rows = c.execute(
            "SELECT id FROM events WHERE task_id=? AND classification='transient' "
            "AND archived_at IS NULL ORDER BY id DESC",
            (task_id,),
        ).fetchall()

        if len(rows) <= keep_last:
            return 0

        to_archive = rows[keep_last:]
        ts = db.now()
        count = 0
        for r in to_archive:
            c.execute(
                "UPDATE events SET archived_at=? WHERE id=?",
                (ts, r["id"]),
            )
            count += 1
        return count


def archive_task_events(task_id: int) -> int:
    """Archive all unarchived transient and task_scoped events of a task.

    Durable events are untouched. Returns count archived.
    """
    with db.conn() as c:
        ts = db.now()
        cur = c.execute(
            "UPDATE events SET archived_at=? WHERE task_id=? "
            "AND archived_at IS NULL AND classification IN ('transient', 'task_scoped')",
            (ts, task_id),
        )
        return cur.rowcount


def event_counts(task_id=None) -> dict:
    """Return {total, active, archived} counts.

    If task_id is given, filter to that task only.
    """
    with db.conn() as c:
        base_where = "task_id=?" if task_id else "1=1"
        params = [task_id] if task_id else []

        total = c.execute(
            f"SELECT COUNT(*) FROM events WHERE {base_where}", params
        ).fetchone()[0]

        active = c.execute(
            f"SELECT COUNT(*) FROM events WHERE {base_where} AND archived_at IS NULL", params
        ).fetchone()[0]

        archived = total - active
        return {"total": total, "active": active, "archived": archived}
