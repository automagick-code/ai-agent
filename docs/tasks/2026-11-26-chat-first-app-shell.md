# Task: Chat-first app shell and integrated local chat

- **Status:** IN PROGRESS — chat-first shell, streaming repair, and docs are checkpointed; owner visual/live behavior check remains.
- **Owner request:** Make the app feel like a normal Windows chat application, keep chat and settings inside one window, show the chat shell before first-run server setup, auto-start the saved model on later launches, and stop the owned server when the app closes.
- **Roadmap link:** [`docs/ROADMAP.md`](../ROADMAP.md), Phase 0.
- **Branch/working tree:** `master`; this work began with pre-existing changes from the initial local baseline. Preserve unrelated changes.
- **Related commits:** Initial baseline `abb058ea9bec18c5998e05472857f4549f36bca0`; this task has not yet been committed.

## Outcome

One app-mode window should contain a left chat sidebar, conversation view, first-run wizard, settings categories, and server status/actions. Completing first-run setup starts the model. Later launches automatically start the saved model. Closing the window requests shutdown of the launcher and its child server. The UI talks to the local llama.cpp server through the local Python service.

## Scope and boundaries

- In scope: desktop-style shell, local chat history, settings categories, server auto-start/control, chat endpoint, close lifecycle, docs.
- Out of scope: a full task orchestrator, online model providers, tools, memory system, streaming/cancellation, actual WSL support.
- Assumption: Edge/Chrome app mode supplies the native Windows minimize/maximize/close window controls.
- Owner check: visually verify the window and first-run flow; verify automatic startup, sending a chat, settings save/restart, and close-to-stop behavior.

## Plan and progress

- [x] Step 1 — replace the setup-first page with the chat-first app shell and in-window setup/settings (**DONE**).
- [x] Step 2 — add integrated local chat and saved chat list (**DONE in source; streaming repair is in `2026-11-26-chat-response-and-controls.md`; history is stored in browser local storage**).
- [x] Step 3 — auto-start on saved setup, allow explicit start/stop, and request stop when the app window closes (**DONE in source; close notification is a browser beacon**).
- [x] Step 4 — update architecture, status, roadmap, changelog (**DONE**).
- [x] Step 5 — run source syntax and diff checks (**DONE**).
- [ ] Step 6 — owner visual and live server/chat check (**PENDING OWNER**).
- [x] Step 7 — commit this coherent goal as a tested source checkpoint; retain owner live check as an open item (**DONE**).

## Implementation notes

| Date/time | Step | Change/evidence | Files/interfaces |
|---|---|---|---|
| 2026-11-26 | 1–4 | Reworked the embedded page into title bar, left sidebar, chat, categories, and first-run overlay. Added local chat API proxy and window-close endpoint. Documented current limits and roadmap. | `gui.py`, `PROJECT_STATUS.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/CHANGELOG.md` |
| 2026-11-26 | 5 | Repaired token-budget exhaustion and no-output behavior with SSE streaming, effort budgets, bottom model/status controls, wizard close, health diagnostics, and targeted no-model tests. | See [`2026-11-26-chat-response-and-controls.md`](2026-11-26-chat-response-and-controls.md) |

## Verification

| Check | Exact command/action | Result | Limits |
|---|---|---|---|
| Python parse/compile | `python3152\python.exe -m py_compile gui.py main.py` | Passed | No server/model launched. |
| UI JavaScript parse | Extract embedded `<script>` and run `node --check` | Passed | Does not verify DOM/runtime behavior. |
| Diff whitespace | `git diff --check` | Passed | No UI behavior coverage. |
| Manual window/chat | Not run in this task | Pending | The configured app auto-starts the model; owner should choose a time when model startup is wanted. |

## Open issues and owner checks

- A browser close beacon is best-effort. Verify closing the Edge/Chrome app window stops the Python launcher and owned llama-server. If it does not, implement a reliable window-liveness mechanism.
- Check that auto-start failure leaves a visible retry control.
- Check that the integrated chat response format works with the local Qwen model and that token/thinking behavior is understandable.
- Confirm the exact visual layout and navigation feel right before treating Phase 0 as complete.

## Handoff / next goal

- Completed: source implementation and syntax checks.
- Not completed: manual UI/GPU integration verification.
- Next recommended small goal: owner checks the window during normal use, reports issues, then address only the verified issues in a follow-up task.
- Commit: see latest focused app-shell/response-fix checkpoint in `git log`.
