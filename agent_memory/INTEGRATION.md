# INTEGRATION — Connecting agent_memory to your app

## Setup (5 steps)

1. **Import and initialize**
   ```python
   from agent_memory import db, tasks, memory, context, loop, tools
   db.set_path("<project data folder>/memory.db")
   db.init_schema()
   ```

2. **Connect a model endpoint** — works with Unsloth or llama-server:
   ```python
   model = loop.http_model_call("http://127.0.0.1:<port>", api_key="...")
   ```

3. **Replace growing chat history** with `loop.run_agent(...)`:
   - Pass `run_command`/file tools as `run_tool` for external actions
   - Memory tools (`memory_write`, `note_failure`, etc.) go through `dispatch` automatically
   - ADVANCED mode rebuilds a flat prompt each step (no growing history)

4. **GUI only needs to READ** these tables: `tasks` (tree), `memories`, `events`, `continuations`

5. **Security**: Never put the API key in the repo; read from a local ignored settings file

## Architecture

```
loop.run_agent()
  → context.build_context()    # flat prompt with task tree + memories + events
  → model_call(messages, tools)  # OpenAI-compatible HTTP endpoint
  → dispatch(tool_name, args)   # memory/task tools via tool_contract validation
  → run_tool(ext_name, args)    # external tools (command runner, file ops)
```
