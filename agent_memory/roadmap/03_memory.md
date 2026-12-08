# STAGE 03 — Durable memory

Goal: write, supersede, search, and retrieve facts by scope. Plain code rules, no model judgment.

## Create `agent_memory/memory.py`
Constants: `KINDS` = preference, constraint, project_fact, file_reference, command, error, decision,
dependency, test_result, next_step, lesson, tool_fact. `SCOPES` = global, project, goal, task, tool.
Default retention by kind: preference, tool_fact → permanent; error, test_result, next_step → task_lived;
all others → long_lived.

- `memory_write(kind, key, value, scope="project", project_id=None, goal_id=None, task_id=None,
  confidence=0.8, source="agent", evidence="", expires_at=None) -> dict`
  - Validate kind/scope (`ValueError`). Scope needs its id: project→project_id, goal→goal_id, task→task_id.
  - Find an ACTIVE memory with the same key, scope and ids.
    - same value → action `duplicate`: raise its confidence to the max of old/new, no new row.
    - different value → mark old `superseded`; new row gets `supersedes=<old id>`; action `superseded`.
    - none → action `created`.
  - Keep `memories_fts` in sync inside this function (only when `db.HAS_FTS5`). No triggers.
  - Return `{"id":..., "action":...}`.
- `memory_get(id) -> dict | None`
- `memory_archive(id)`: status `archived`, set `archived_at`.
- `memory_search(query, project_id=None, goal_id=None, task_id=None, limit=20) -> list`
  - Only status `active` and not expired (`expires_at` empty or in the future).
  - With FTS5: sanitize query to alphanumeric words, match as `"w1" OR "w2"`. Otherwise `LIKE` on key/value.
  - Only rows whose scope applies: global, plus project/goal/task rows matching the ids given.
  - Order: task > goal > project > global, then newest first. Update `last_accessed_at` on returned rows.
- `memory_for_context(project_id=None, goal_id=None, task_id=None, max_items=20, max_chars=4000) -> list`
  - All applicable active memories. If the same key exists at several scopes, keep only the most
    specific one. Order: task, goal, project, global; within a scope, newest first.
  - Stop when `max_items` or `max_chars` (sum of key+value) is reached.

## Tests: `tests/test_03_memory.py`
- create → duplicate → superseded sequence; old row status is `superseded` and still in the table
- task-scope memory overrides project-scope memory with the same key in `memory_for_context`
- a task memory for task A is NOT returned for task B
- expired memory is not returned
- archived memory is not returned
- search finds a memory by a word in its value
- invalid kind / missing scope id raise ValueError
- `max_items` is honored

## Done when
All tests pass. Log it. Next: `04_events.md`.
