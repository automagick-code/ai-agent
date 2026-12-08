# STAGE 05 — Continuation records and context builder

Goal: rebuild a SMALL prompt from the database every turn. This replaces chat history.
This is the heart of the project.

## Create `agent_memory/continuation.py`
- `continuation_write(task_id, objective, completed=None, important_files=None, next_action="",
  constraints=None, open_questions=None) -> id` (lists stored as JSON text)
- `continuation_latest(task_id) -> dict | None` (lists decoded). If the task has none, fall back to the
  nearest ancestor that has one.

## Create `agent_memory/context.py`
- `estimate_tokens(text) -> int` = `len(text)//4 + 1`
- `build_context(project_id, goal_id, task_id, user_request, budget_tokens=3000, max_events=6) -> dict`
  Returns `{"text": str, "tokens": int, "over_budget": bool, "sections": {name: tokens}}`.
  Text uses these headers, in this order:
  ```
  === GOAL PATH ===        (tasks.breadcrumb)
  === ACTIVE TASK ===      (title, description, acceptance criteria, attempts so far)
  === WHERE I LEFT OFF === (latest continuation: objective, done, files, next action, constraints, questions)
  === KNOWN FACTS ===      (memory_for_context: "- [scope] key: value")
  === RECENT STEPS ===     (recent_events: "- event_type: summary"; summaries only, never full content)
  === USER REQUEST ===
  ```
  Omit a section if it has no content (except GOAL PATH, ACTIVE TASK, USER REQUEST).
  If over budget, shrink in this order: drop oldest recent steps → drop memories from the end
  (least specific first) → shorten each recent-step summary to 80 chars. NEVER drop GOAL PATH,
  ACTIVE TASK, WHERE I LEFT OFF, or USER REQUEST. If still over, set `over_budget` True.

## Tests: `tests/test_05_context.py`
- output has the headers in the right order
- breadcrumb text and the active task title appear
- the continuation's next_action appears
- 200 events of 5000 chars each → tokens still < budget_tokens, and no raw 5000-char content is in the text
- with a tiny budget (300) the GOAL PATH, ACTIVE TASK, and USER REQUEST still appear
- continuation falls back to the parent task's record
- `estimate_tokens("")` is 1

## Done when
All tests pass. Log it. Next: `06_scenario.md`.
