# STAGE 09 — Self-check, docs, finish

Goal: a one-command check and short docs so the module can be linked into the main project later.

## Create
- `agent_memory/selfcheck.py`: runs the unittest suite programmatically (no GUI), prints
  `PASS: N tests` or `FAIL: ...` with failing names, exits 0/1. Also prints `HAS_FTS5`.
- `agent_memory/README.md` (under 60 lines): what it is; the 10-line example below; the test command;
  where data lives (`agent_memory/data/memory.db`); tables and what each holds.
  Example to include: create project/goal/tasks, `set_active`, `memory_write`, `build_context`, `run_agent` with a fake model.
- `agent_memory/INTEGRATION.md` (under 50 lines), for the future human:
  1. `from agent_memory import db, tasks, memory, context, loop, tools`
  2. `db.set_path(<project data folder>/memory.db)`, then `db.init_schema()`
  3. Model endpoint: `loop.http_model_call("http://127.0.0.1:<port>", api_key=...)`
     (works with Unsloth or llama-server; both expose `/v1/chat/completions`)
  4. Replace the app's growing chat history with `loop.run_agent(...)`; pass `run_command`/file tools as `run_tool`
  5. A GUI only needs to READ these tables: tasks (tree), memories, events, continuations
  6. Never put the API key in the repo; read it from a local ignored settings file
- `agent_memory/FINISHED.md`: date, test count, one paragraph of what exists, and any open issues from BUILD_LOG.md.

## Tests: `tests/test_09_selfcheck.py`
- `selfcheck` module imports and its runner function returns a summary dict with `passed` and `failed` keys
  (do not make the test call the full suite recursively; use a stub or a tiny suite)

## Done when
All tests pass, `python agent_memory/selfcheck.py` prints PASS, and FINISHED.md exists.
Log it, commit if possible, then STOP. Do not add features.
