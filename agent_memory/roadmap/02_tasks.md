# STAGE 02 — Task tree

Goal: projects, goals, nested tasks, one active task, breadcrumb, and completion that advances.

## Create `agent_memory/tasks.py` (use `db.conn()`; return plain dicts)
States: created, active, blocked, done, failed, cancelled.
- `create_project(name, root_path=None) -> id`
- `create_goal(project_id, title, description="") -> id`
- `add_task(goal_id, title, parent_id=None, description="", acceptance_criteria="", priority=0) -> id`
- `get_task(task_id) -> dict | None`, `list_children(task_id) -> list`
- `set_active(task_id)`: sets it `active`; any other active task in the same goal goes back to `created`.
  Raise `ValueError` if the task is done/cancelled.
- `get_active(goal_id) -> dict | None`
- `breadcrumb(task_id) -> str`. Lines: `Goal: <title>`, then `Task: <title>` for each ancestor
  (top first), then last line `Active subtask: <title>` if the task has a parent, else `Active task: <title>`.
- `next_task(goal_id) -> dict | None`: next not-done, not-cancelled LEAF task (no children) in tree order
  (by priority desc, then id; depth first).
- `complete_and_advance(task_id, result_summary) -> dict | None`:
  - `ValueError` if summary is empty.
  - mark done, set `completed_at` and `result_summary`.
  - if all siblings under a parent are done, mark the parent done too
    (summary: `Completed subtasks: <titles joined by ; >`), and repeat upward.
  - then `next_task(goal_id)`; if found, `set_active` it and return it; else return None.
- `bump_attempts(task_id) -> int` increments and returns `attempts`.
- `set_status(task_id, status)` validates against the state list.

## Tests: `tests/test_02_tasks.py` (use DBTestCase)
- build project/goal/4 tasks plus 2 subtasks under task 4
- only one task active after two `set_active` calls
- breadcrumb for a subtask has all 3 line types in order
- completing both subtasks auto-completes the parent
- `complete_and_advance` returns the next leaf; returns None when everything is done
- empty summary raises ValueError
- `set_active` on a done task raises ValueError
- `bump_attempts` returns 1, 2, 3

## Done when
All tests (01 and 02) pass. Log it. Next: `03_memory.md`.
