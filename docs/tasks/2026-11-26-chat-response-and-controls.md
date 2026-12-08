# Task: Fix stalled chat replies and move model controls to the composer

- **Status:** IN PROGRESS — implementation and no-model checks complete; owner live verification remains.
- **Owner request:** Diagnose why replies appear to hang; add a setup exit; put model/server selection and effort in the chat composer area; remove the normal stop-server button; show connection/port health; expose model thinking while it is generated.
- **Roadmap link:** [`docs/ROADMAP.md`](../ROADMAP.md), Phase 0.
- **Branch/working tree:** `master`; preserve the existing uncommitted chat-first shell and project-direction docs.
- **Related commits:** workflow `b1e36e967b88c998d22388df5eaaea4c667d9de9`; vision `e8263a6f23ead54c3ab1f8845900cace088be4a7`.

## Outcome

The user can see model connection and generation progress, change the active model and effort from the composer, leave setup without being trapped, and receive a visible final response even when the model emits separate reasoning. The app-owned server starts automatically and stops only when the app closes or when a model/settings change requires a restart.

## Scope and boundaries

- In scope: root cause in server log, streaming chat, reasoning extraction/display, effort budget, bottom composer controls, server diagnostics, wizard exit, docs and checks.
- Out of scope: long-horizon agent loop, general CLI, online provider, tools, memory, and broad server settings management.
- Confirmed evidence: log shows a 4,096-token response ending `truncated = 1` after about 73.6 seconds, with no visible final answer recorded. The UI waits for the complete HTTP response before rendering and expects `message.content` only.
- Owner verification: run the app, use the wizard exit, send a short prompt at Low effort, inspect the visible reasoning/final answer and connection port, then close the app and confirm the process stops.

## Plan and progress

- [x] Step 1 — inspect settings, llama-server log, and bundled server help (**DONE**).
- [x] Step 2 — add streamed response handling and separate reasoning/final rendering (**DONE**).
- [x] Step 3 — add bottom model and effort controls; auto-restart only when selection/settings change (**DONE**).
- [x] Step 4 — add setup exit and bottom server/port status with health details (**DONE**).
- [x] Step 5 — update architecture/status/help docs and record exact checks (**DONE**).
- [ ] Step 6 — owner-run model/UI verification (**PENDING OWNER**).
- [x] Step 7 — create a focused implementation checkpoint after no-model checks (**DONE; owner verification remains open**).

## Implementation notes

| Date/time | Step | Change/evidence | Files/interfaces |
|---|---|---|---|
| 2026-11-26 | 1 | `ui_settings.json` has `max_tokens=4096`, thinking enabled. The log shows the latest generation still emitting reasoning beyond 1,800 tokens and a prior request ending at exactly 4,096 generated tokens with `truncated=1`. | `logs/llama-server.log`, `config/ui_settings.json` |
| 2026-11-26 | 1 | Bundled `llama-server --help` supports `--reasoning`, `--reasoning-format`, `--reasoning-effort`, `--reasoning-budget`. Official llama.cpp server docs describe reasoning output in `reasoning_content`; a per-request `thinking_budget_tokens` path is documented in server code/discussion. | Local runtime help; [official server docs](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md); [llama.cpp discussion](https://github.com/ggml-org/llama.cpp/discussions/21445) |
| 2026-11-26 | 2–5 | Added streamed separate reasoning/final events, per-request budgets, bottom model/effort controls, closeable wizard, explicit diagnostics, docs, and no-model tests. | `gui.py`, `config/config.json`, `tests/test_local_chat.py`, current app docs |

## Verification

| Check | Exact command/action | Result | Limits |
|---|---|---|---|
| Server option inspection | `runtime\llama.cpp\llama-server.exe --help` filtered for reasoning options | Confirmed relevant flags exist | Does not verify a live prompt. |
| Server log diagnosis | Read current `logs/llama-server.log` tail | Found output cap exhaustion and truncated generation | Process/health checks on logged ports timed out; current server ownership/state is not yet confirmed. |
| No-model regression tests | `python3152\python.exe -m unittest discover -s tests -v` | 3 tests passed | Initial invocation found a test import path issue; the test now inserts the project root and passes. No inference ran. |
| Python compile | `python3152\python.exe -m py_compile gui.py main.py` | Passed | Syntax only. |
| UI JavaScript parse | Extract embedded `<script>` and run `node --check` | Passed | Does not verify browser interaction. |
| Diff whitespace | `git diff --check` | Pending final pass | |
| UI/model behavior | Pending owner-run check after changes | Pending | Requires an actual loaded model and short inference. |

## Open issues and owner checks

- Verify whether this exact b12774 build honors `thinking_budget_tokens` and per-request effort as expected; if it ignores an option, rely on supported server startup defaults and document the limitation.
- Verify the streamed schema returns Qwen's reasoning in `reasoning_content` and the answer in `content`.
- Verify closing the window stops the launcher and its child process.
- User says setup/config currently has no exit; add **Close setup** in the same-window overlay.

## Handoff / next goal

- Completed: root-cause evidence, implementation, docs, and no-model regression checks.
- Not completed: live model response/UI verification and focused commit.
- Next recommended goal: owner runs one short prompt at Low effort, checks Details and wizard close, then confirms window close stops the app-owned server.
- Commit: see current task commit in `git log`.
