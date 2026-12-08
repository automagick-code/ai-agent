# STAGE 01 — Package skeleton and SQLite database

Goal: a working SQLite database layer. SQLite ships with Python: nothing to install.

## Create
- `agent_memory/__init__.py` (empty), `agent_memory/tests/__init__.py` (empty)
- `.gitignore` line: `agent_memory/data/`
- `agent_memory/db.py`:
  - `DB_PATH` default = `<package folder>/data/memory.db`; `set_path(path)` changes it.
  - `conn()` context manager: opens sqlite3 to DB_PATH (create parent dir), `row_factory=sqlite3.Row`,
    `PRAGMA foreign_keys=ON`, commits on success, rolls back on error, always closes.
  - `now()` returns UTC ISO text ending in `Z`.
  - `init_schema()` idempotent (safe to call twice). Creates tables below, sets `schema_version`.
  - `HAS_FTS5` (bool): True if `CREATE VIRTUAL TABLE temp.t USING fts5(x)` works.
    If True, also create virtual table `memories_fts` using fts5(key, value); rowid = memories.id.
  - `get_setting(key, default=None)`, `set_setting(key, value)` (text values).
- `agent_memory/tests/base.py`: `DBTestCase(unittest.TestCase)`; setUp makes a temp dir
  (`tempfile.TemporaryDirectory(ignore_cleanup_errors=True)`), calls `db.set_path(...)` and `db.init_schema()`.

## Tables (all ids INTEGER PRIMARY KEY; timestamps TEXT)
- `schema_version(version)`, `settings(key PRIMARY KEY, value)`
- `projects(id, name, root_path, created_at, updated_at)`
- `goals(id, project_id, title, description, status DEFAULT 'created', created_at, updated_at)`
- `tasks(id, goal_id, parent_id, title, description, status DEFAULT 'created', priority DEFAULT 0,
  acceptance_criteria, result_summary, attempts DEFAULT 0, created_at, updated_at, completed_at)`
- `memories(id, kind, key, value, scope, project_id, goal_id, task_id, confidence DEFAULT 0.8, source,
  evidence, status DEFAULT 'active', supersedes, retention_class, last_accessed_at, archived_at,
  expires_at, created_at, updated_at)`
- `events(id, project_id, goal_id, task_id, event_type, classification, content, summary,
  retention_class, archived_at, created_at)`
- `continuations(id, task_id, objective, completed, important_files, next_action, constraints,
  open_questions, created_at)`  (list fields stored as JSON text)

## Tests: `tests/test_01_db.py`
- init_schema twice causes no error
- every table above exists
- settings round trip; missing key returns default
- an exception inside `conn()` rolls back (insert then raise, row absent)
- `now()` ends with `Z`
- print `HAS_FTS5` (do not fail either way)

## Done when
All tests pass. Log it. Next: `02_tasks.md`.
