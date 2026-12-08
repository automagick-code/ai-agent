# agent_memory — Autonomous Agent Memory System

A self-contained Python module for persistent memory, task management, and tool-driven agent loops. Zero external dependencies — SQLite with FTS5 search.

## Quick Start

```python
from agent_memory import db, tasks, memory, context, loop

db.set_path("./data/memory.db")
db.init_schema()

# Task tree: project → goal → tasks
proj = tasks.create_project("Build agent")
goal = tasks.create_goal(proj, "Memory module")
t1 = tasks.add_task(goal, "Database layer")
t2 = tasks.add_task(goal, "Task management")
tasks.set_active(t2)

# Durable memory (scoped: global/project/goal/task)
memory.memory_write("preference", "run_style", "run without asking", scope="global")

# Build context for the agent (truncated to budget)
ctx_text = context.build_context(task_id=t2)["text"]

# Run agent loop with a fake model (replace with http_model_call in production)
class Fake:
    def __call__(self, messages, tools=None):
        return {"content": "All done", "tool_calls": []}

result = loop.run_agent(
    ctx=tools.Ctx(project_id=proj, goal_id=goal, task_id=t2),
    user_request="Write the memory module",
    model_call=Fake(),
)
```

## Testing

```bash
python -m unittest discover -s agent_memory/tests -t .
python agent_memory/selfcheck.py   # one-command check
```

## Data & Schema

All data lives in `agent_memory/data/memory.db` (SQLite).

| Table | Purpose |
|-------|---------|
| `tasks` | Hierarchical task tree (project → goal → task), with status, attempts, breadcrumb |
| `memories` | Durable facts with kind, key, value, scope (global/project/goal/task) and FTS5 search |
| `events` | Append-only log: tool_call, tool_result, model_response, error, file_read, command_run |
| `continuations` | Progress checkpoints for recovery across sessions |
| `settings` | Key-value store (mode, max_attempts, etc.) |
