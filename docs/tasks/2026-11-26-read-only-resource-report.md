# Task: Build the read-only model and hardware report

- **Status:** IN PROGRESS
- **Owner request:** Prepare the model/server before building orchestration. Show trustworthy model metadata, hardware capacity, fit estimates, and recommendations through both an agent-friendly CLI and the app GUI.
- **Roadmap link:** [`docs/ROADMAP.md`](../ROADMAP.md), Phase 1, items 2–5.
- **Branch/working tree:** `master`; clean before this task.
- **Related commits:** `e8b2273` (GGUF inventory), `19c8ddc` (clean-state estimates), `620e13c` (report contract).

## Outcome

An explicit report operation presents current hardware and selected/local model metadata, the exact configured llama.cpp command, and fit-tool estimates. The GUI and CLI use the same Python service and report schema. Report generation must not change settings, launch the model server, perform inference, restart/stop any server, or auto-apply recommendations.

## Scope and boundaries

- In scope: standard-library model metadata inspection; live CPU/RAM/disk/GPU observations with source and timestamp; bundled llama.cpp build/capability inspection; explicit `llama-fit-params` estimates; JSON CLI output; GUI report view; provenance, confidence, and unavailable states; focused tests and docs.
- Out of scope: inference or performance benchmarks; applying/restarting settings; background model downloads; automatic resource allocation; installing pip packages; claiming a speed ranking without comparable measurements.
- Assumptions: the current bundled CUDA runtime and two local GGUFs are the first supported case; probes run only on an explicit report action; when external occupancy is present, show it as shared GPU use and lower fit confidence.
- Decisions requiring owner input: none for this read-only slice. Keep the three recommendation goals configurable; show `insufficient_measurements` for speed/memory ranking until comparable benchmarks exist.

## Plan and progress

- [x] Step 1 — implement a dependency-free GGUF metadata reader and sourced hardware/runtime snapshot.
- [x] Step 2 — build per-model context estimates and headroom candidate data using the bundled fitter, preserving per-device values and warnings.
- [x] Step 3 — expose one report operation through CLI JSON/text and a GUI page using the same service.
- [x] Step 4 — run focused parser/service tests and syntax checks; update architecture, parity, roadmap, user docs, and this record.
- [x] Step 5 — review and commit the completed slice.

Update a step's status before starting it and immediately after it completes. Add concise dated notes below if the plan changes.

## Implementation notes

| Date/time | Step | Change/evidence | Files/interfaces |
|---|---|---|---|
| 2026-11-26 | Planning | Report contract defined: per-field provenance, separate memory-source readings, null/unavailable values, confidence reasons, estimate-only behavior, and no apply action. | `docs/MODEL_RUNTIME_AND_RESOURCES.md` |
| 2026-11-26 | Implementation | Added bounded, standard-library GGUF v1–v3 metadata/tensor inventory; Windows CPU/RAM/disk probes; NVIDIA and llama.cpp device/build probes; local model profiles; per-context bundled fitter estimates; configurable fit/headroom, speed/memory, and safe-context goals. The report remains estimate-only and marks confidence low. | `resource_report.py` |
| 2026-11-26 | Interface | Added `main.py --report-resources` text/JSON mode and Settings → Hardware & model with shared goal/reserve inputs and a readable report view plus expandable raw JSON. The `GET /api/resource-report` endpoint calls the same service. No inference or setting writes occur. | `main.py`, `gui.py` |
| 2026-11-26 | Robustness | Fixed an initial metadata parsing slowdown by caching GGUF file size instead of stat-ing once per string. Fit targets incorporate a conservative external-occupancy adjustment on the supported single-NVIDIA-GPU path; raw hardware readings and the adjustment are both disclosed. | `resource_report.py`, `docs/MODEL_RUNTIME_AND_RESOURCES.md` |

## Verification

| Check | Exact command/action | Result | Limits |
|---|---|---|---|
| Baseline repository state | `git status --short` | Clean before task work | Does not validate runtime behavior |
| Python compile | `python3152\python.exe -m py_compile resource_report.py main.py gui.py tests\test_resource_report.py` | Passed | Syntax only |
| Regression suite | `python3152\python.exe -m unittest discover -s tests -v` | 9 tests passed | GUI endpoint is mocked; no visual app launch |
| CLI help | `python3152\python.exe main.py --help` | Passed; report options documented | Does not invoke hardware probes |
| Live read-only report | `python3152\python.exe main.py --report-resources --format text` and JSON equivalent | Completed in about 8 seconds; discovered two local GGUFs, reported live hardware/build info and 4K/8K/16K/32K estimates; no inference | Snapshot was machine-specific; all fit results remain low confidence and are not load-validated |
| Diff whitespace | `git diff --check` | Passed | Git emitted only expected LF-to-CRLF working-tree notices |

## Open issues and owner checks

- The new GGUF reader has not been cross-checked with upstream `gguf-py`; preserve its strict bounds and low-confidence labeling until cross-validation is added.
- Windows process and GPU per-process APIs are restricted in this execution environment. Report GPU process allocations as unavailable when `nvidia-smi` does not expose them; never represent missing rows as zero use.
- The app's current process starts a model server automatically on launch. Report tests must avoid calling `launch_app()` and must mock external executables; no inference is authorized in this task.

## Handoff / next goal

- Completed: report contract and local model/runtime inventory.
- Completed: application service, CLI, GUI report view, mocked endpoint coverage, and focused tests. Owner visual review is pending because launching this app automatically launches the configured model server.
- Owner correction after this task: the separate **Hardware & model** report was not the intended settings experience. Capacity controls should be integrated into **Model & server**, and the destination is a full option catalog plus goal/budget-driven automatic adjustment. The report is only a reusable probe/CLI foundation.
- Next recommended small goal: build model-on-discovery profile caching and an exact, versioned llama-server option catalog from the configured executable's own `--help`; see [`2026-11-26-integrated-llama-settings.md`](2026-11-26-integrated-llama-settings.md).
- Commit: `adf678d` (`Add read-only model resource report`).
