"""Task tree management — projects, goals, nested tasks."""
from agent_memory import db

STATES = ("created", "active", "blocked", "done", "failed", "cancelled")


def create_project(name: str, root_path=None) -> int:
    """Create a project and return its id."""
    ts = db.now()
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO projects (name, root_path, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (name, root_path, ts, ts),
        )
        return int(cur.lastrowid)


def create_goal(project_id: int, title: str, description: str = "") -> int:
    """Create a goal under a project and return its id."""
    ts = db.now()
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO goals (project_id, title, description, status, created_at, updated_at) "
            "VALUES (?, ?, ?, 'created', ?, ?)",
            (project_id, title, description, ts, ts),
        )
        return int(cur.lastrowid)


def add_task(goal_id: int, title: str, parent_id=None, description: str = "",
             acceptance_criteria: str = "", priority: int = 0) -> int:
    """Create a task under a goal (or as subtask), return its id."""
    ts = db.now()
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO tasks (goal_id, parent_id, title, description, status, priority, "
            "acceptance_criteria, created_at, updated_at) VALUES (?, ?, ?, ?, 'created', ?, ?, ?, ?)",
            (goal_id, parent_id, title, description, priority, acceptance_criteria, ts, ts),
        )
        return int(cur.lastrowid)


def _row_to_dict(row):
    """Convert a sqlite3.Row to a plain dict."""
    if row is None:
        return None
    return dict(row)


def get_task(task_id: int):
    """Get a single task as dict, or None."""
    with db.conn() as c:
        return _row_to_dict(c.execute(
            "SELECT * FROM tasks WHERE id=?", (task_id,)
        ).fetchone())


def list_children(task_id: int) -> list:
    """List direct child tasks of a task, ordered by priority desc then id."""
    with db.conn() as c:
        rows = c.execute(
            "SELECT * FROM tasks WHERE parent_id=? ORDER BY priority DESC, id",
            (task_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def set_active(task_id: int) -> None:
    """Set task as active; deactivate other active tasks in same goal.

    Raises ValueError if the task is done or cancelled.
    """
    task = get_task(task_id)
    if not task:
        raise ValueError(f"Task {task_id} not found")
    if task["status"] in ("done", "cancelled"):
        raise ValueError(f"Cannot activate a {task['status']} task")
    with db.conn() as c:
        ts = db.now()
        # Deactivate other active tasks in same goal
        c.execute(
            "UPDATE tasks SET status='created', updated_at=? WHERE goal_id=? AND status='active'",
            (ts, task["goal_id"]),
        )
        # Activate this one
        c.execute(
            "UPDATE tasks SET status='active', updated_at=? WHERE id=?",
            (ts, task_id),
        )


def get_active(goal_id: int):
    """Get the currently active task in a goal, or None."""
    with db.conn() as c:
        return _row_to_dict(c.execute(
            "SELECT * FROM tasks WHERE goal_id=? AND status='active'", (goal_id,)
        ).fetchone())


def goal_line(goal_id) -> str:
    """The goal on its own, for when no task is active."""
    with db.conn() as c:
        row = c.execute("SELECT title FROM goals WHERE id=?", (goal_id,)).fetchone()
    return f"Goal: {row['title']}" if row else ""


def breadcrumb(task_id: int) -> str:
    """Build breadcrumb string: Goal, ancestors, then current task label."""
    task = get_task(task_id)
    if not task:
        return ""
    # Get goal title
    with db.conn() as c:
        goal_row = c.execute(
            "SELECT title FROM goals WHERE id=?", (task["goal_id"],)
        ).fetchone()
    lines = [f"Goal: {goal_row['title']}"]
    # Walk ancestors
    ancestors = []
    t = task
    while t and t.get("parent_id"):
        parent = get_task(t["parent_id"])
        if parent:
            ancestors.append(parent)
            t = parent
    ancestors.reverse()
    for anc in ancestors:
        lines.append(f"Task: {anc['title']}")
    # Current task label
    if task.get("parent_id"):
        lines.append(f"Active subtask: {task['title']}")
    else:
        lines.append(f"Active task: {task['title']}")
    return "\n".join(lines)


def _leaf_tasks(goal_id: int) -> list:
    """Get all leaf tasks (no children) for a goal, ordered by priority desc then id."""
    with db.conn() as c:
        rows = c.execute(
            """SELECT t.* FROM tasks t
               WHERE t.goal_id=? AND t.id NOT IN (SELECT parent_id FROM tasks WHERE parent_id IS NOT NULL)
               ORDER BY t.priority DESC, t.id""",
            (goal_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def next_task(goal_id: int):
    """Get the next not-done, not-cancelled leaf task in tree order.

    Order: priority desc, then id; depth-first within branches.
    Returns dict or None.
    """
    with db.conn() as c:
        rows = c.execute(
            """SELECT t.* FROM tasks t
               WHERE t.goal_id=? AND t.status NOT IN ('done', 'cancelled')
               AND t.id NOT IN (SELECT parent_id FROM tasks WHERE parent_id IS NOT NULL)
               ORDER BY t.priority DESC, t.id""",
            (goal_id,),
        ).fetchall()
        return [dict(r) for r in rows][0] if rows else None


def complete_and_advance(task_id: int, result_summary: str):
    """Complete a task and auto-advance to the next active leaf.

    Mark done, set completed_at and result_summary. If all siblings (and ancestors)
    are done, mark them done too. Then activate the next leaf task if any.
    Raises ValueError if summary is empty.
    Returns the newly activated task dict or None.
    """
    if not result_summary:
        raise ValueError("result_summary must not be empty")

    with db.conn() as c:
        ts = db.now()
        c.execute(
            "UPDATE tasks SET status='done', result_summary=?, updated_at=?, completed_at=? WHERE id=?",
            (result_summary, ts, ts, task_id),
        )
        # Auto-complete ancestors in the same connection
        _chain_complete(c, task_id)

    # Activate next leaf (outside conn to avoid lock contention)
    goal = get_task(task_id)
    nxt = next_task(goal["goal_id"])
    if nxt:
        set_active(nxt["id"])
        return get_task(nxt["id"])
    return None


def _chain_complete(c, task_id):
    """Recursively mark ancestors done if all siblings are done. Uses existing conn."""
    rows = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not rows:
        return
    pid = rows["parent_id"]
    if not pid:
        return
    siblings = c.execute(
        "SELECT status FROM tasks WHERE parent_id=?", (pid,)
    ).fetchall()
    if all(r["status"] == "done" for r in siblings):
        sib_titles = c.execute(
            "SELECT title FROM tasks WHERE parent_id=?", (pid,)
        ).fetchall()
        titles = "; ".join(r["title"] for r in sib_titles)
        auto_summary = f"Completed subtasks: {titles}"
        ts = db.now()
        c.execute(
            "UPDATE tasks SET status='done', result_summary=?, updated_at=?, completed_at=? WHERE id=?",
            (auto_summary, ts, ts, pid),
        )
        _chain_complete(c, pid)


def bump_attempts(task_id: int) -> int:
    """Increment and return the attempts counter for a task."""
    with db.conn() as c:
        c.execute(
            "UPDATE tasks SET attempts=attempts+1, updated_at=? WHERE id=?",
            (db.now(), task_id),
        )
    task = get_task(task_id)
    return task["attempts"]


def set_status(task_id: int, status: str) -> None:
    """Set a task's status. Validates against allowed states."""
    if status not in STATES:
        raise ValueError(f"Invalid status '{status}'; must be one of {STATES}")
    with db.conn() as c:
        c.execute(
            "UPDATE tasks SET status=?, updated_at=? WHERE id=?",
            (status, db.now(), task_id),
        )
