# STAGE 07 — Tool layer, validation, attempt budget, normal mode

Goal: expose the memory system as model-callable tools with precise error messages.

## Create `agent_memory/tools.py`
- `@dataclass Ctx: project_id, goal_id, task_id` (task_id is updated by tools that change the active task).
- `TOOLS`: dict name → `{"description", "params": {field: {"type","required","max_length","enum"}}}`.
  Tools and params:
  - `task_add(title ≤120 req, description ≤500, parent_id int)` → add under ctx.goal_id
  - `task_set_active(task_id int req)`
  - `task_complete(result_summary ≤500 req)` → complete_and_advance on ctx.task_id; update ctx.task_id; return next task or null
  - `task_status()` → breadcrumb, next task, attempts
  - `memory_write(kind enum req, key ≤60 req, value ≤500 req, scope enum[global,project,goal,task])`
  - `memory_search(query ≤100 req, limit int ≤20)`
  - `note_failure(note ≤300 req)` → log an `error` event, `bump_attempts`; return `{"attempts": n, "action": "retry"|"escalate"}`;
    escalate when attempts ≥ setting `max_attempts` (default 3)
  - `save_progress(objective ≤200 req, completed list, next_action ≤300, important_files list, constraints list)` → continuation_write
- `schemas() -> list`: OpenAI-style function schemas for ENABLED tools only.
- `tool_contract(name) -> str`: human-readable limits, e.g. `description: maximum 60 characters`.
- `set_tool_enabled(name, bool)` / `is_enabled(name)` via settings key `tool_enabled.<name>` (default on).
- `get_mode()` / `set_mode("normal"|"advanced")` via settings (default "advanced").
- `dispatch(name, args, ctx) -> dict`: returns `{"ok": True, "result": ...}` or `{"ok": False, "error": str}`. NEVER raises.
  Exact error formats: `unknown tool 'x'`, `tool 'x' is disabled`, `missing required argument 'x'`,
  `unknown argument 'x'`, `x must be a string`, `x is 82 characters; maximum is 60.`
  Also logs `tool_call` and `tool_result` events.

## Tests: `tests/test_07_tools.py`
- each error format above is produced exactly
- `task_complete` advances and updates ctx.task_id
- `memory_write` then `memory_search` through dispatch
- `note_failure` ×3 → third returns "escalate"; changing `max_attempts` to 2 changes it
- a disabled tool is missing from `schemas()` and rejected by dispatch
- `tool_contract` mentions every max_length
- mode round trip; bad mode raises ValueError

## Done when
All tests pass. Log it. Next: `08_loop.md`.
