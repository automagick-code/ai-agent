# STAGE 04 — Events and eviction

Goal: log everything the agent does, classify it by a lookup table, and evict old noise from
active use without deleting anything.

## Create `agent_memory/events.py`
Lookup table `EVENT_RULES` (event_type → classification, retention_class):
- user_message → task_scoped, task_lived
- model_response → transient, transient
- tool_call → transient, transient
- tool_result → transient, transient
- file_read → transient, transient
- file_write → task_scoped, task_lived
- command_run → transient, transient
- error → task_scoped, task_lived
- decision → durable, long_lived
- task_update → task_scoped, task_lived
- plan_created → task_scoped, task_lived
- memory_write → durable, long_lived
Unknown type → `ValueError`.

Functions:
- `log_event(event_type, content, project_id=None, goal_id=None, task_id=None, summary=None) -> id`
  Store content cut to 20000 chars. If summary is None, use the first 200 chars of content (single line).
- `recent_events(task_id, limit=6, include_archived=False) -> list` (newest first; dicts).
- `evict_transient(task_id, keep_last=5) -> int`: set `archived_at` on all but the newest `keep_last`
  TRANSIENT events of that task that are not already archived. Return count. Never deletes.
- `archive_task_events(task_id) -> int`: set `archived_at` on every unarchived transient and
  task_scoped event of the task (used when a task is completed). Durable events are untouched.
- `event_counts(task_id=None) -> dict` with `total`, `active`, `archived`.

## Tests: `tests/test_04_events.py`
- each rule in the table gives the right classification
- unknown type raises ValueError
- 30 command_run events then `evict_transient(keep_last=5)` → 25 archived, 5 active, total still 30
- default summary is at most 200 chars and has no newline
- 30000-char content is stored as 20000 chars
- `archive_task_events` leaves durable events unarchived
- `recent_events` hides archived rows by default and shows them with `include_archived=True`

## Done when
All tests pass. Log it. Next: `05_context.md`.
