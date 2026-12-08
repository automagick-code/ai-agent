# STAGE 08 — Agent loop (model is injected, so tests need no model)

Goal: a loop that rebuilds a small prompt every step instead of growing a chat history.

## Create `agent_memory/loop.py`
- `SYSTEM_PROMPT` (under 120 words): you are an autonomous agent; use tools; call `save_progress`
  after each milestone; `memory_write` for durable facts; `note_failure` when an attempt fails
  (if it says escalate, stop and report); `task_complete` when the active task is finished.
- `run_agent(ctx, user_request, model_call, run_tool=None, extra_tools=None, max_steps=50) -> dict`
  - `model_call(messages, tools) -> message dict` (OpenAI shape, may contain `tool_calls`).
  - `run_tool(name, args) -> str` runs external tools (like run_command); `extra_tools` are their schemas.
  - ADVANCED mode, each step: `messages = [system, user]` where user =
    `build_context(...)` text + `\n=== LAST RESULT ===\n` + last tool output cut to 1500 chars.
    History is NOT carried. Offer `tools.schemas() + extra_tools`.
  - NORMAL mode: ordinary growing message list; when over 20 messages, drop the oldest after the
    first two. Offer only `extra_tools`. No memory tools, no context builder.
  - For each tool call: memory tools go to `dispatch`, others to `run_tool`. Log `tool_call`/`tool_result`
    events (summary only) and a `model_response` event for text replies.
  - No tool calls → return `{"status":"done","final":text,"steps":n}`.
    `note_failure` returning escalate → `{"status":"escalate",...}`. Step limit → `{"status":"max_steps",...}`.
    Tool exceptions become the tool result text; the loop never crashes.
- `http_model_call(base_url, api_key=None, model="local", timeout=300) -> callable`
  POST `{base_url}/v1/chat/completions` with `urllib`, header `Authorization: Bearer <key>` if a key is given,
  body `{"model","messages","tools"}`; return `choices[0].message`. On HTTP error raise
  `RuntimeError` with status and first 500 chars of the body.

## Tests: `tests/test_08_loop.py` (scripted fake model, no network)
- fake model issues `memory_write`, `save_progress`, `task_complete`, then a final text → status done, task completed
- 40-step run: the token size of every prompt stays under 4500 (flat, not growing)
- `note_failure` ×3 → status escalate
- an unknown external tool name without `run_tool` becomes an error result, not a crash
- normal mode: memory tools are not offered, and the message list is trimmed
- `http_model_call` against a tiny `http.server` thread on `127.0.0.1` port 0 serving a canned reply:
  check the path, the auth header, and the returned message

## Done when
All tests pass. Log it. Next: `09_finish.md`.
