# Roadmap

## North star

The product is a long-horizon orchestrator: an agent that plans, executes, resumes, delegates, incorporates feedback, and verifies work on the local machine. Everything before Phase 5 exists to make that core work reliably — model profiling, hardware-aware tuning, safe restart/rollback, and observable recovery. Broad tool quantity is secondary until this foundation proves out.

## Product principles

1. Standalone from Hermes: this app owns its server process and does not depend on or import Hermes at runtime.
2. Local-first with provider neutrality: local llama.cpp is preferred; online planners/workers are allowed behind an adapter.
3. Measured, not guessed: model capabilities, hardware capacity, and performance baselines drive tuning — no silent auto-tuning.
4. Safe by default: server changes restart only the owned process; failures restore the last-known-good profile.
5. Visible execution: task state, progress, and evidence are durable even when raw model reasoning is not available.
6. Broad access, no per-action prompts: the eventual computer-control mode has no app-imposed sandbox (Windows UAC boundaries documented explicitly).

Updated 2026-11-26. The owner clarified that model/runtime quality and hardware-aware loading come before agent orchestration. Later phases are proposals; distinguish them from implemented behavior.

## Cross-cutting delivery rule

Every implementation goal follows [`CONTRIBUTING.md`](../CONTRIBUTING.md): plan in a task record, update steps as they change, run and record appropriate checks, update public-quality docs, review the diff, and make a focused commit. Every feature should follow [`docs/CLI_GUI_PARITY.md`](CLI_GUI_PARITY.md), so an agent has a command line and the owner has direct GUI control connected to the same behavior and help.

## Phase 0 — dependable app shell and model lifecycle

**Purpose:** make the app a reliable place to build and operate the agent.

- First-run model/server setup in the chat-first app shell.
- In-app server settings, automatic startup after setup, and server shutdown when the app closes.
- Integrated local chat and chat history.
- Model/runtime diagnostics, streaming, and actionable recovery.

**Current state:** shell, wizard exit, auto-start, settings categories, integrated streaming chat, bottom model/effort controls, and bottom server diagnostics are implemented in source. Owner reports chat/model operation. A screenshot shows the saved llama-server path in the wizard but a blank path field in Settings; its value remains in `config/ui_settings.json` and should be rechecked during settings-profile synchronization.

## Phase 1 — model metadata, hardware inventory, and runtime capability baseline

**Purpose:** know what the model contains, what this computer has available, and what the exact bundled server can use before tuning or building agent logic.

Follow [`docs/MODEL_RUNTIME_AND_RESOURCES.md`](MODEL_RUNTIME_AND_RESOURCES.md) as the design source of truth.

The read-only report task is complete as a service/CLI/UI prototype. The owner clarified that this is only foundation work; the intended product is an integrated model/server settings workspace. Follow [`MODEL_RUNTIME_AND_RESOURCES.md`](MODEL_RUNTIME_AND_RESOURCES.md), **Corrected product direction**, before expanding the report.

1. Capture the exact bundled llama-server version, help, device list, supported API features, and startup/load logs.
2. Inventory CPU, total/free RAM, GPU/backend/total/free VRAM, driver, process use, and disk free space through read-only probes.
3. Extract current GGUF metadata into a normalized per-model profile while preserving raw and unknown fields.
4. Integrate hardware capacity and model estimates into **Model & server**, rather than a separate settings destination.
5. Build a curated settings list for configuration-relevant llama-server flags, organized by category; connect each configurable option to GUI help, validation, command generation, and restart policy.
6. Cache GGUF metadata when a model is first discovered; refresh by file identity or explicit rescan.
7. Add goal/budget-based recommendation previews that adjust supported options for GPU-only headroom or GPU plus a host-RAM budget, then later apply through owned-server restart/readiness/rollback.
8. Record a repeatable baseline for load time, prompt processing, generation speed, peak RAM/VRAM, stable context, and instruction-following quality.

**Initial boundary:** no silent auto-tuning or adaptive restarts until inventory and baseline are trustworthy.

**Progress:** the shared read-only report backend and narrow CLI are implemented. Capacity controls now appear in **Model & server**, Windows probe processes are hidden, and missing values are human-readable. GGUF header profiles are cached at startup/discovery. A curated settings list organized by category is searchable with typed overrides that validate against the configured binary, persist them, and preview the resulting launch command. Remaining work includes complete raw metadata values, explicit dependency/applicability states, goal-driven automatic changes, and validated apply/restart/rollback. The report is still estimate-only and low-confidence; it does not prove a fit.

**Exit gate:** exact model metadata, hardware snapshot, executable capabilities, effective launch profile, and baseline are inspectable and repeatable. Estimates and missing probes are labeled honestly.

## Phase 2 — validated profiles and manual tuning

**Purpose:** improve the current llama.cpp/CUDA setup while preserving a known-good configuration.

- Generate GUI and CLI controls from the same typed catalog. Show explanations, ranges/choices, availability/dependency state, and whether a change applies to a request or requires a server restart.
- Preview the generated command. Keep configuration values separate from the generated command text.
- Add measured Balanced, Prefer speed, and Fit larger model recommendations with explicit memory headroom.
- Add server-change staging: atomically save, restart only the owned server, check health/readiness, and restore the last-known-good profile if startup fails.
- Add Auto Adjust as an explicit, initially opt-in policy. At first, apply recommendations only at startup/model switch or idle boundaries and explain each change. Preserve manual overrides.

**Exit gate:** GUI/CLI parity, validated supported flags, dependency explanations, safe restart, and rollback are demonstrated.

## Phase 3 — live monitoring and bounded recovery

**Purpose:** detect pressure and recover without restart thrashing or losing work.

- Show server process/health, load time, prompt/generation rates, GPU/VRAM, CPU, RAM, disk and logs where measurable.
- Derive warning thresholds and reserve margins from baseline evidence.
- Never restart during active generation merely to follow a resource metric.
- On confirmed OOM/process exit, capture diagnostics and optionally try one documented fallback; preserve chat state and stop retrying if it fails.
- Later let the owner choose notify-only, automatic safe fallback, or ask-before-recovery.

## Phase 4 — evaluate specialized memory-tier runtimes

- Identify the target model architecture and separate weight, active-context/KV-cache, and persistent-agent-memory sizing.
- Benchmark current llama.cpp CPU/GPU/MoE controls before replacing the runtime.
- Study Strata as a specialized MoE and hardware-aware setup reference. Evaluate actual model, OS, CUDA/backend, API, packaging, and license fit.
- Study StrataFlow separately; its public README currently describes a custom CPU engine with GPU backends still to come and a personal non-commercial source-available license.
- Add another backend only if it meets a measured need and passes correctness, performance, Windows/CUDA, packaging, license, and API-compatibility checks.
- Treat SSD expert streaming as a specialized slower tier, not equivalent generic RAM/VRAM or transparent failover.

## Phase 5 — prove the long-horizon orchestrator

**Purpose:** prove the central product idea using a known, measured model/runtime profile.

1. Select owner-approved multi-stage evaluation tasks and completion evidence.
2. Define provider-neutral task state: goal, plan, dependencies, step status, inputs/outputs, blockers, decisions, delegation, and verification evidence.
3. Keep local llama.cpp as the preferred first provider behind an adapter; retain a replaceable online provider path.
4. Persist and resume tasks after app restart; identify incomplete or uncertain actions.
5. Show durable progress and concise status. Do not make recovery depend on raw model reasoning.
6. Add only the tools needed for the selected tasks.
7. Verify completion, recover failed steps, incorporate user feedback, and report evidence.

**Exit gate:** selected tasks resume after interruption, execute dependent steps with relevant persisted context, incorporate feedback, use at least one bounded delegated subtask, and provide evidence.

Active implementation records belong in [`docs/tasks/`](tasks/README.md). The runtime research and design are recorded in [`docs/tasks/2026-11-26-model-runtime-resource-plan.md`](tasks/2026-11-26-model-runtime-resource-plan.md).

## Phase 6 — memory and tool/skill foundations

**Purpose:** give the agent reliable knowledge and repeatable actions.

- Define a memory layout for global/user guidance, projects, tasks, tools, skills, and dated observations.
- Candidate: human-readable canonical memory files plus SQLite indexing/search; compare this with a database-canonical design before committing.
- Keep provenance, timestamps, source references, and correction history with memories. Separate raw notes from summaries so a summary can be rebuilt.
- Decide what enters each model request: always-pinned rules, current task state, recent events, and query-selected memories, all subject to an explicit context budget.
- Add a searchable tool and skill catalog with versioned manifests, argument schemas, description constraints, examples, and validators.
- Validate a tool/skill before enabling it. If invocation fails, retain the error and tested correction as reusable documentation rather than repeatedly improvising.
- Start with the coherent execution slice from Phase 5, then add frequently useful local tools.

## Phase 7 — broad computer control and autonomy

**Purpose:** give the agent the computer access the owner requested.

- Support local file operations, process/shell execution, application control, and desktop UI interaction under the Windows account running the app.
- Add WSL interaction after Windows task execution and recovery are reliable.
- Initial owner requirement: broad actions without per-action confirmation and without an app-imposed sandbox. A configurable permission and restriction system is a much later goal.
- Keep a visible action history, target paths/processes, command results, and recovery/checkpoint records. This is observability, not an approval prompt.
- Document Windows account and UAC boundaries. The app should not claim it can bypass Windows protections or silently acquire administrator rights.
- Develop recovery behavior for interrupted commands and partially completed multi-file operations.

## Phase 8 — worker agents and resource scheduling

**Purpose:** delegate bounded work without exhausting the machine.

- Define a worker-agent contract: task brief, permitted inputs, expected output format, time/token budget, status, and evidence returned to the orchestrator.
- Support local workers and online workers behind the provider/agent interfaces.
- Reuse the Phase 1–3 system and model monitor for scheduling GPU/VRAM, RAM, CPU, disk, server processes, and model metadata.
- Build a resource scheduler that decides whether to launch another server, reuse an existing app-owned worker, queue work, lower model settings, use CPU offload, or request a remote worker.
- Keep the scheduler's decision visible and adjustable. Never kill or adopt a server process the app does not own without an explicit ownership mechanism.
- Measure CPU/GPU combinations and any SSD-backed cache/offload path on representative workloads. Treat SSD as persistent/slow capacity, not equivalent to RAM or VRAM.

## Phase 9 — inspect Hermes and selectively reuse ideas

**Purpose:** learn from the working parts of Hermes without importing incompatible pieces blindly.

- Identify concrete Hermes behaviors worth studying, such as memory retrieval, skill/tool registration, task resumption, or worker management.
- For each candidate, inspect its source, interface, dependencies, license, and runtime assumptions first.
- Prefer adopting a complete, compatible component through a stable interface over copying scattered code fragments.
- Record why a component was reused, adapted, or rejected. Keep the standalone runtime and resource ownership model intact.

## Phase 10 — packaging and recovery

- Produce a release assembly with portable Python, app source, selected CUDA runtime, licenses, and setup guidance.
- Keep model weights optional or owner-provided unless distribution rights and size are intentionally addressed.
- Validate on a clean Windows profile and document administrator/elevation requirements, backups, and recovery.

## Decisions to make with the owner

- Select the first long-horizon evaluation tasks and what counts as verified completion.
- Choose memory's canonical storage after comparing readable files plus SQLite indexing with database-canonical storage.
- Decide which online-model connection methods to implement first; browser copy/paste remains exploratory.
- Decide whether model-emitted reasoning should be displayed whenever available or only when explicitly enabled. The guaranteed UI feature is a visible execution trace.
- Define how much parallel worker execution the machine should allow by default after hardware measurements exist.
- Choose which Hermes behavior to investigate first after a concrete behavior is named.
- Choose baseline quality/speed/context priority, fixed evaluation prompts, Auto Adjust policy, and safe memory headroom after hardware inventory exists.

## Prioritization rule

Do not implement agent logic on an unprofiled runtime. Establish model metadata, exact server capabilities, and repeatable hardware-aware profiles first. Every phase should be documented as proposed, partial, or complete with evidence; do not report plans as implemented capabilities.
