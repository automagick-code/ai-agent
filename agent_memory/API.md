# API Reference — agent_memory

## db.py
- `set_path(path)` — change the database file path
- `conn()` — context manager opening sqlite3 with row_factory and foreign_keys
- `now()` — UTC ISO timestamp ending in Z
- `init_schema()` — idempotent table creation + FTS5 triggers
- `HAS_FTS5` — bool, True if FTS5 extension is available
- `get_setting(key, default=None)` — read a settings value
- `set_setting(key, value)` — store a text setting value

## tasks.py
- `create_project(name, root_path=None) -> id` — create a project
- `create_goal(project_id, title, description="") -> id` — create a goal
- `add_task(goal_id, title, parent_id=None, ...)` — create a task (nested via parent_id)
- `get_task(task_id) -> dict | None` — get single task
- `list_children(task_id) -> list` — direct children ordered by priority desc, id
- `set_active(task_id)` — activate one task per goal; raises on done/cancelled
- `get_active(goal_id) -> dict | None` — current active task
- `breadcrumb(task_id) -> str` — "Goal: / Task: / Active subtask:" lines
- `next_task(goal_id) -> dict | None` — next leaf not done/cancelled
- `complete_and_advance(task_id, result_summary) -> dict | None` — mark done, auto-complete ancestors, activate next
- `bump_attempts(task_id) -> int` — increment and return attempts counter
- `set_status(task_id, status)` — validate and set status

## memory.py
- Constants: `KINDS` (12 kinds), `SCOPES` (global/project/goal/task/tool), default retention by kind
- `memory_write(kind, key, value, scope, ..., confidence, source, evidence, expires_at) -> {id, action}` — creates/supersedes/duplicates; FTS5 sync
- `memory_get(id) -> dict | None` — single memory
- `memory_archive(id)` — soft-delete
- `memory_search(query, project_id, goal_id, task_id, limit) -> list` — FTS5 or LIKE fallback, scope filtering
- `memory_for_context(project_id, goal_id, task_id, max_items, max_chars) -> list` — deduped by key (most specific wins), size-limited

## events.py
- Constants: `EVENT_RULES` dict mapping 12 event types → (classification, retention_class)
- `log_event(event_type, content, ..., summary) -> id` — caps content at 20KB, summaries at 200 chars
- `recent_events(task_id, limit, include_archived) -> list` — newest first, archived hidden by default
- `evict_transient(task_id, keep_last=5) -> int` — archives excess transient events, never deletes
- `archive_task_events(task_id) -> int` — archive all non-durable task events
- `event_counts(task_id=None) -> {total, active, archived}` — counts with optional task filter

## continuation.py
- `continuation_write(task_id, objective, completed, important_files, next_action, constraints, open_questions) -> id` — lists stored as JSON text
- `continuation_latest(task_id) -> dict | None` — lists decoded from JSON; falls back to nearest ancestor with a record

## context.py
- `estimate_tokens(text) -> int` = `len(text)//4 + 1`
- `build_context(project_id, goal_id, task_id, user_request, budget_tokens=3000, max_events=6) -> dict` — assembles prompt from breadcrumb, active task, continuation, memories, recent events, and user request. Event summaries capped at 80 chars. Budget enforcement: drops RECENT STEPS, then trims memories from end. Returns {text, tokens, over_budget, sections}.
