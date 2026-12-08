# Changelog

## 2026-11-26 — Model/server screenshot fixes

- Fixed duplicate DOM IDs that made the configured llama-server path appear blank in Settings.
- Fixed metadata rendering that emitted literal `null` placeholders, and removed the redundant full metadata-key table.
- Recorded the clarified direction: curate configuration-relevant flags, show common and advanced settings without duplication, and cache per-model recommendations from hardware/runtime data until explicitly recalculated.

## 2026-11-26 — Integrated model/server settings correction

- Removed the separate Hardware & model navigation destination and placed the capacity controls in the Model & server workspace.
- Suppressed Windows console windows for llama.cpp helper probes and replaced missing values in the visible report with human-readable unavailable/not-set labels.
- Recorded the corrected target: metadata cached when models are discovered, complete settings sourced from the selected server binary's help, and goal/budget-driven profile adjustment with an explainable command preview.
- Added typed option draft editors, executable-specific validation, persistent overrides, safe argv construction, and a command preview that does not save settings or start/load a model. Goal-based auto-adjustment, applicability rules, and restart rollback remain future work.

## 2026-11-26 — Cache model profiles on discovery

- Read GGUF header metadata when the application starts or scans a model folder, then cache the parsed profile by canonical path, size, modified time, and parser version.
- Added selected-model metadata cards and an expandable GGUF metadata key/type inventory to **Model & server**, plus `GET /api/model-profile`.
- Kept generated metadata cache out of Git and added no Python dependencies. Tensor weights are never read by the profile parser.

## 2026-11-26 — Discover llama.cpp options from the configured server

- Added a version-specific parser/cache for the configured executable's exact `--version` and `--help`, including all aliases, defaults, explicit ranges/choices, environment variables, and action-only commands.
- Added a curated, searchable, grouped settings list to **Model & server**. The current bundled build reports configuration-relevant flags organized by category: common settings first, advanced controls separately. Action-only and built-in-download commands are hidden from the default view.
- Helper inspections run with Windows console windows suppressed. The settings list has typed editors for supported values; goal-driven automatic adjustment is not implemented yet.

## 2026-11-26 — Read-only model and hardware report

- Added a dependency-free GGUF metadata/tensor-header reader and live hardware/runtime inventory, plus per-device fit estimates from the bundled `llama-fit-params.exe`.
- Added the Settings → **Hardware & model** report and `main.py --report-resources` CLI text/JSON output, both using `resource_report.build_report`.
- Added report goal selection for fit/headroom, speed/memory balance, and maximum safe context. Speed ranking explicitly reports insufficient data; no goal applies a setting.
- Added no-inference tests for GGUF validation, estimator parsing, report composition, CLI JSON, and the GUI endpoint. Model fit remains unverified until owner-approved actual loads are measured.
- Added task record `docs/tasks/2026-11-26-read-only-resource-report.md`.

## 2026-11-26 — Chat response and server controls repair

- Diagnosed the missing reply from the server log: a request consumed the full 4,096 generated-token ceiling and ended truncated after about 73.6 seconds; the old UI waited for completion and only read final `content`.
- Added separate streamed reasoning and final text, per-request Off/Low/Medium/High thinking budgets, and a three-minute visible request timeout.
- Moved model selection and effort to the bottom composer, removed the normal stop control, and added automatic server restart when model/settings changes require it.
- Added a setup exit and server Details panel with health check, port, process ID, executable, and recent log output.
- Live model/UI verification remains pending with the owner.

## 2026-11-26 — Incremental contributor workflow and surface parity

- Added public-repository contributor instructions, an incremental task/verification/commit workflow, a reusable task template, and records for current app-shell and documentation goals.
- Required focused goals, step-by-step progress updates, recorded checks, explicit owner verification, and focused commits for reliable rollback and handoff.
- Specified that future capabilities map shared operations and state to both an agent-friendly CLI and GUI controls, with linked searchable help and the same validation.
- Clarified that the current project does not yet have the general-purpose CLI; parity is a product requirement for future work.

## 2026-11-26 — Long-horizon agent direction

- Recorded the owner-confirmed north star: reliable long-horizon orchestration and task execution is the central goal and should precede broad secondary features.
- Documented local-first but replaceable model providers, online planning as an option, delegated workers, durable task state, visible execution traces, broad eventual computer control, and machine resource management.
- Re-sequenced the roadmap around proving an end-to-end long-task loop before expanding tools.
- Marked memory storage, online connection method, evaluation tasks, and worker concurrency as open choices rather than silently deciding them.

## 2026-11-26 — Integrated app shell

- Replaced the server setup landing page and separate chat window with a single-window app shell: top app bar, left chat sidebar, local chat list, and integrated conversation view.
- Moved llama-server setup into a first-run overlay shown after the chat shell opens; completing setup starts the model.
- Added automatic server startup on later launches, a model start/stop control in the app bar, and a browser close beacon that shuts down the launcher and its child server.
- Added in-app settings categories and automatic model restart after saving active server settings.
- Added a non-streaming local chat endpoint that proxies to llama.cpp's OpenAI-compatible API; chat history is stored in browser local storage.
- Updated architecture, roadmap, and status docs. Manual UI and live inference verification are still pending.

## 2026-11-26 — Local GUI and llama-server baseline

- Added standalone launcher window with first-run llama-server wizard and editable settings.
- Added app-owned llama.cpp child process startup/shutdown, local log capture, and separate built-in chat window.
- Selected project-local native CUDA llama.cpp runtime and recorded pinned release hashes/notices.
- Added Qwen3.5 thinking-mode control after identifying hidden reasoning as a source of generated-token and response-time totals.
- Simplified tracked configuration to the settings the active launcher consumes.
- Added maintainer handoff, architecture, project brief, roadmap, decisions, operations, audit, and historical archives.
- Archived disconnected agent/tool modules and obsolete aspirational planning files; removed confirmed generated junk.
- Initialized local Git history with a source-only baseline (see repository history for the commit hash).

## Documentation convention

Add dated entries for user-visible behavior, architecture changes, decisions, and significant cleanup. Keep implementation status explicit and distinguish manual verification from syntax/static checks.

## 2026-11-26 — Compact composer controls

- Replaced the full effort selector with a small sparkle button that expands a menu; the chosen effort remains visible in the button tooltip.
- Made the gateway address/status the clickable diagnostics control. Clicking it checks health and opens details; clicking it again collapses the panel.
- Reduced the model picker's width while keeping the selected model name visible.
- Added task record `docs/tasks/2026-11-26-compact-chat-controls.md`.
