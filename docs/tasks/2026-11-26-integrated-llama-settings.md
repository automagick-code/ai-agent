# Task: Integrate the complete llama.cpp model/server configuration workspace

- **Status:** IN PROGRESS
- **Owner request:** Keep model selection, concise model metadata, hardware-based settings, and relevant llama.cpp launch options together in one **Model & server** configuration workspace. Build and cache an approximate per-model recommendation when each model is discovered, then let **Recalculate values** refresh that profile without dumping a report. Show relevant flags once, with current values, enabled/disabled controls, context limits, and related options grouped together. Hide view-only commands, omit low-value download presets, and separate common from advanced settings. The llama-server path and all visible missing values must render correctly.
- **Roadmap link:** [`docs/ROADMAP.md`](../ROADMAP.md), Phase 1 and Phase 2; design source [`docs/MODEL_RUNTIME_AND_RESOURCES.md`](../MODEL_RUNTIME_AND_RESOURCES.md).
- **Branch/working tree:** `master`; prior completed report commit `d40d079`.
- **Related commits:** `d40d079` (`Add read-only model resource report`).

## Outcome

Deliver a complete model/server configuration workspace generated from the exact configured `llama-server.exe` capabilities, with persistent GGUF profiles, understandable settings and help, hardware-aware goal/budget adjustment, command preview, and controlled apply/restart/health/rollback. The read-only report is a reusable probe foundation and must not be treated as completion of this product goal.

## Scope and boundaries

- In scope: cache model metadata on discovery; capture executable version and full `--help`; enumerate every supported flag including action-only and unavailable options; typed option schema; grouped/searchable GUI; GPU-only headroom and GPU+host-memory budgets; draft profile auto-adjustment; command preview; matching CLI; staged apply/restart/readiness/rollback; accurate explanations, provenance, and limits.
- Out of scope for initial steps: agent orchestration, remote providers, broad model benchmarking, and claiming SSD as a deterministic RAM/VRAM tier.
- Assumptions: use the project-local CUDA llama.cpp build as the initial runtime; exact option support comes from the selected executable's own `--help`, with upstream [llama.cpp server docs](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) as explanatory reference; profiles and hardware observations remain machine-local and Git-ignored.
- Decisions requiring owner input: none before building a first functional option catalog and draft-preview flow. Keep exact headroom percentage and host-RAM budget user-configurable.

## Plan and progress

- [x] Step 1 — correct the UI target and document the owner-confirmed behavior and memory/offload limits (**DONE**).
- [x] Step 2 — move capacity controls into **Model & server**, suppress probe console windows, and render missing values as clear labels (**DONE**).
- [x] Step 3 — create model profiles when files are discovered, cache by file identity/parser version, and display selected-model metadata (**DONE**).
- [x] Step 4 — capture the configured executable's version/help and build a typed catalog for every option; identify configuration flags versus action-only flags (**DONE**).
- [x] Step 5a — render the complete catalog in searchable groups with help, explicit choices/ranges, defaults, environment variables, action-only state, and restart notes (**DONE**).
- [x] Step 5b — generate typed editable controls from the catalog, validate overrides against the selected executable, safely build argv, persist them, and preview the exact command without applying or loading a model (**DONE**).
- [ ] Step 5c — add explicit dependency/applicability and unavailable-reason rules for model/backend-specific flags (**TODO**).
- [ ] Step 6 — make the selected GPU/RAM budget goal draft an automatic setting profile; show per-tier estimates and exact generated command before apply (**TODO**).
- [ ] Step 7 — implement owned-server restart, health/readiness, effective-setting diagnostics, and last-known-good rollback; add matching CLI and verification (**TODO**).

Each implementation step should be a small commit. Update this task record and public docs before/after each step. Never claim a soft memory target is a hard limit.

## Implementation notes

| Date/time | Step | Change/evidence | Files/interfaces |
|---|---|---|---|
| 2026-11-26 | 1 | Owner clarified that a separate report tab is not the goal. A model-on-discovery profile, complete executable-driven settings, same-page capacity controls, and goal-based auto-adjust are required. | `docs/MODEL_RUNTIME_AND_RESOURCES.md`, `docs/ROADMAP.md` |
| 2026-11-26 | 2 | Removed separate resource navigation destination, placed its controls under Model & server, formatted missing visible values, and configured Windows helper processes to use `CREATE_NO_WINDOW`/`SW_HIDE`. The bundled server help is 789 lines for this build; capability inventory must be complete and version-specific. | `gui.py`, `resource_report.py`, `tests/test_resource_report.py` |
| 2026-11-26 | 2 | The current estimate still invokes the fitter several times per discovered model; hiding windows fixes the visible flash but does not yet optimize the probe workload for only the selected model/goal. | `resource_report.py` |
| 2026-11-26 | 3 | Added a standard-library persistent profile store with invalidation on path/size/mtime/parser changes. App startup and model-folder scans populate it; the selected profile shows architecture, context, layer/embedding dimensions, tensor counts/types, and an expandable key/type inventory. | `model_profiles.py`, `gui.py`, ignored `config/model_profiles.json` |
| 2026-11-26 | 4 | Captured the current server build's 789-line help into 268 parsed option records: 263 configurable flags and 5 action-only commands. Parsed aliases, explicit defaults/choices/ranges, environment variables, and restart status; generated a searchable grouped catalog that loads in Model & server. Capability cache is ignored and tied to executable identity/catalog schema. | `server_capabilities.py`, `gui.py`, ignored `config/server_capabilities.json` |
| 2026-11-26 | 5b | Added typed draft controls for discovered flags (including bool pairs, enums, numbers, and multi-value options), server-side validation against this executable, persisted overrides, safe argv generation, and a side-effect-free command preview endpoint/button. App-owned base settings are identified as managed to avoid duplicate flags; action-only commands cannot be saved. | `server_capabilities.py`, `gui.py`, `tests/test_server_capabilities.py`, `tests/test_resource_report.py` |
| 2026-11-26 | Screenshot correction | Fixed duplicate `settings-server` DOM IDs that caused the executable path to be written onto the settings container instead of the input. Fixed `reportElement()` so null placeholders do not become literal text nodes, and removed the exhaustive metadata key/type table in favor of a concise model summary. | `gui.py`, `tests/test_resource_report.py` |

## Verification

| Check | Exact command/action | Result | Limits |
|---|---|---|---|
| Local server capability inspection | `runtime/llama.cpp/llama-server.exe --help` with output captured | 789 lines for the current bundled binary; includes GPU placement, CPU/MoE placement, KV cache, `--fit`, load/lazy modes, server/API/logging and other options | Help is version-specific; must be refreshed on binary change |
| Local server capability inventory | `python3152\python.exe` with `ServerCapabilityStore.inspect(runtime/llama.cpp/llama-server.exe)` | 789 help lines; 268 option records (263 configurable, 5 action-only) | Current machine/runtime-specific; cache invalidates when executable identity or catalog schema changes |
| Regression suite | `python3152\python.exe -m unittest discover -s tests -v` | 20 tests passed | No inference; browser-backed UI is not visually launched |
| Python syntax | `python3152\python.exe -m py_compile model_profiles.py server_capabilities.py resource_report.py gui.py tests\test_model_profiles.py tests\test_server_capabilities.py tests\test_resource_report.py` | Passed | Does not render the GUI |
| Embedded browser JavaScript syntax | Extract `gui.PAGE` script to ignored `work\gui-syntax.js`, then `node --check work\gui-syntax.js` | Passed after correcting an extra closing brace in the editor renderer | Syntax only; no visual app launch |
| UI review | Not launched | Owner check remains available after checkpoint | GUI launch starts configured model automatically |

## Open issues and owner checks

- The option catalog still needs a careful relevance review: hide view-only and built-in-download commands, organize high-value settings separately from low-use advanced controls, and add dependencies/applicability reasons for model/backend-specific options. The screenshot showed the metadata table was also redundant and should stay removed.
- Recommendations should be computed once per newly discovered model and cached against model-file identity, hardware snapshot, and llama.cpp build. A user action labeled “Recalculate values” should refresh that cache and update the setting fields without showing a raw report.
- A request like “use 20 GiB RAM” is a target, not a hard guarantee unless an applicable runtime argument enforces it. mmap/page cache and disk-backed weights are not a generic SSD failover feature.
- The current metadata parser is not cross-checked against upstream `gguf-py`; cache invalidation and unsupported/corrupt files need focused tests.
- Runtime options and numeric ranges vary by llama.cpp build. If the selected binary cannot expose or parse an option, represent that honestly rather than guessing.

## Handoff / next goal

- Completed: capacity controls are on Model & server; Windows helper console flashes are suppressed; the screenshot’s blank server path was traced to duplicate DOM IDs and fixed; literal `null` text nodes are fixed; exhaustive metadata rows were removed; GGUF metadata profiles are cached; the current-build option catalog is searchable and typed overrides have validation, persistence, safe argv construction, and side-effect-free preview.
- Not completed: relevance/priority curation of all flags, one unified settings editor for app-managed and optional flags, per-model hardware recommendation caching, user-triggered recalculation that updates settings, explicit applicability/dependency rules, effective-setting validation, restart health/rollback, and full CLI parity.
- Next recommended goal: curate the exact configured binary’s option inventory into common, advanced, and hidden/non-configuration items; unify core and optional settings so each flag appears once; then add the hardware-keyed per-model draft recommendation cache and a Recalculate values action.
- Checkpoint commits: `26aa78a` (`Integrate capacity controls into model settings`), `2c9b317` (`Cache GGUF metadata profiles on discovery`), `91474b3` (`Discover llama.cpp options from runtime`).
