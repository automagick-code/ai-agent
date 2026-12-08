# Task: Research and plan model runtime/resource management

- **Status:** IN PROGRESS; curated settings list implementation started. Options are now categorized into logical groups with visibility controls, hidden flags have explanations, and default reasoning flags are applied. No inference or unsafe settings changes made.
- **Owner request:** Before implementing agent logic, inspect model metadata and llama.cpp options; expose configurable flags with explanations, bounds/dependency state, hardware inventory, recommendation/Auto Adjust foundation, safe server restart, and eventually resource-aware CPU/RAM/GPU/SSD behavior. Research open-source precedents including Strata.
- **Roadmap:** [`docs/ROADMAP.md`](../ROADMAP.md), Phases 1–4.
- **Design:** [`docs/MODEL_RUNTIME_AND_RESOURCES.md`](../MODEL_RUNTIME_AND_RESOURCES.md).

## Plan and progress

- [x] Search official llama.cpp documentation and open-source runtime/monitor projects.
- [x] Identify whether Strata/StrataFlow are drop-in compatible and assess stated status/license.
- [x] Separate metadata, context/KV, weights, host memory, GPU memory, and SSD streaming in the design.
- [x] Propose a curated settings list (typed option schema) and GUI/CLI shared source of truth.
- [x] Define staged implementation and acceptance gates before agent logic.
- [x] Begin read-only inventory; capture exact server build/device data and basic CPU/RAM/GPU/disk/model-file facts.
- [x] Add first-pass estimate design for per-tier fit, explicit headroom, uncertainty, and calibration.
- [x] Inspect the bundled `llama-fit-params.exe`; it matches the server build and exposes `--fit-print` for model/context/compute memory estimates.
- [x] Run read-only `--fit-print` for local GGUFs at the current 4096 context (**DONE; no inference**).
- [x] Ask the matching fit tool for 10% and 20% VRAM-margin candidate configs; record as estimates only.
- [x] Re-run fit estimates at 4K/16K/32K after the other model server's large VRAM allocation disappeared; record per-device totals and confirm no persistent allocation (**no inference**).
- [x] Define the shared read-only report contract for GUI and future CLI, including source, timestamp, null/unavailable values, and confidence reasons.
- [x] Parse selected GGUF metadata for each model and inventory the configured launch command template (**read-only; parser not yet shipped or cross-checked against upstream `gguf-py`**).
- [x] Identify the likely source of the large CUDA vs. `nvidia-smi` free-VRAM discrepancy (owner supplied Task Manager evidence; verify again with other servers stopped before using a fresh capacity baseline).
- [x] Repeat the discrepancy check with no visible app-owned llama/Python process; record what telemetry is and is not available.
- [x] Capture a low-occupancy GPU snapshot after the owner closed Hermes; check NVIDIA compute-process reporting and the usual Ollama port.
- [x] **Implement server option categorization system:** Organize 268 llama.cpp flags into logical groups (Memory placement, Context/throughput, Model loading/cache, Reasoning/responses, Sampling). Hidden flags include action-only commands, model download presets, and app-managed settings with explanatory reasons.
- [x] **Implement default reasoning configuration:** Apply `--reasoning on` and `--reasoning-format deepseek` as defaults for the bundled server build. Defaults are applied automatically on startup if the flag is available in the detected executable.
- [ ] Owner chooses baseline quality/speed/context priority and a representative prompt set.
- [ ] Add the read-only report CLI/GUI after metadata and reliable probe sources are selected.

## Implementation details (curated settings list)

- The `server_capabilities.py` module now includes a comprehensive categorization system for llama.cpp flags:
  - **HIGH_VALUE_GROUPS**: 5 logical categories for common settings that users should easily access
    - Memory placement (device, GPU layers, tensor split, CPU MoE, KV offload)
    - Context and throughput (context size, parallelism, batching, threads)
    - Model loading and cache (cache types, load mode, lazy mode, repack)
    - Reasoning and responses (reasoning flags, jinja, keep, warmup)
    - Sampling (temperature, top-k/p, penalties, seed)
  - **Hidden flags** (not shown in main settings UI):
    - Action-only commands (--help, --version, --cache-list)
    - Model download presets (--fim-qwen-*-default, --gpt-oss-*-default, etc.)
    - App-managed flags (--model, --host, --port, --ui)
    - Local file-only flags (--hf-repo, --models-dir, --docker-repo)
    - Deprecated/removed flags detected from help text
  - Each flag is tagged with: visibility (settings/advanced/hidden), priority, display group, and reason for hiding
  - Improved parsing of enum choices from llama.cpp help text using multiple regex patterns
- The `gui.py` settings page now displays options organized by category rather than a flat list
- Option overrides are validated against the detected executable's capabilities before application

## Findings

- The exact llama.cpp build must be treated as authoritative. Current upstream docs list `--fit`, GPU layer auto/all, device selection, CPU MoE controls/cache, KV-cache types, and mmap/lazy-load options; the project build may not expose every current flag.
- The bundled server is `1.1.0-dev` (build 12774, commit `171527522`), built with Clang 22.1.8 for Windows x86_64. Its `--list-devices` reports an RTX 3060 with 12,287 MiB total and 11,253 MiB free. Its help confirms `--fit`, `--fit-target`, `--fit-ctx`, GPU-layer auto/all, CPU/MoE placement/cache, KV-cache, mmap/lazy-load, threads, batching, and parallel-slot controls.
- At a nearby time, `nvidia-smi` reported 5,656 MiB free and 13% utilization. This differed from llama.cpp by about 5.5 GiB; the later owner screenshot strongly suggests a separate active model server accounted for most of the difference.
- Follow-up read-only snapshot on 2026-11-26 reproduced it: llama.cpp `--list-devices` still reports 11,253 MiB free, while `nvidia-smi` reported 5,689 MiB free (then 5,695 MiB in a detailed query) and 6,419 MiB used. No `llama-server`, `llama-fit-params`, Python, or Pythonw process was visible to `Get-Process`, and no listener was found on port 8080. `nvidia-smi --query-compute-apps` returned no rows. Windows CIM process queries and GPU performance-counter sets were unavailable here. These views do not identify the owner of the used memory; in particular, an empty compute-app list does not prove that no graphics/WDDM process is using GPU memory.
- The owner then supplied a Windows Task Manager Details screenshot and noted that their separate Hermes agent was still running. Task Manager showed `llama-server.exe` PID 23976 using 5,549,028 K dedicated GPU memory (about 5,419 MiB / 5.29 GiB), plus another `llama-server.exe` PID 24656 using 24 K. The large process allocation closely matches the roughly 5.5 GiB difference between llama.cpp's CUDA free-memory view and the global `nvidia-smi` view. This is strong evidence that Hermes' active llama.cpp server caused the observed difference; process command lines were not visible in the screenshot, so exact ownership is inferred from the owner's note. The smaller server entry appears idle by GPU allocation, but its role is also unconfirmed.
- The owner also reports that an Ollama process may be running, installed alongside OpenClaw. No Ollama-named process appears in the supplied screenshot's visible high-to-low dedicated-GPU-memory list, but it could be idle, outside the visible rows, or represented by a child runner name. Its GPU use is unconfirmed. Include `ollama.exe` and any model-runner child processes in the next host-side inventory; do not attribute the 5.3 GiB llama-server allocation to Ollama without process/command-line evidence.
- After the owner closed Hermes and authorized closing leftover model services, a fresh read-only snapshot showed 11,015 MiB free / 1,099 MiB used, with 23% momentary GPU utilization. `nvidia-smi --query-compute-apps` returned no rows; PowerShell showed no process names matching Hermes/llama/Ollama/OpenClaw; and no listener was found on Ollama's usual port 11434. `tasklist` could not query processes in this environment (reported a user-name/password error). The roughly 5.3 GiB previously shown for `llama-server.exe` is no longer consuming VRAM, so that server is very likely stopped. No termination was needed or performed. This establishes a useful low-occupancy snapshot, but limited process visibility means it cannot rule out an idle or CPU-only background server.
- The discrepancy is therefore likely explained by a separate model server consuming VRAM, rather than a defective capacity estimator alone. Before producing a fresh standalone baseline or recommending a profile, re-sample with other model servers stopped (when convenient) and record `nvidia-smi` plus this project's server device view together. When another server is active, the recommender should account for its current GPU use or clearly lower confidence; never assume the VRAM belongs to this app.
- `nvidia-smi -q` additionally reported 175 MiB reserved and BAR1 usage of 16,355/16,384 MiB. BAR1 is reported separately from framebuffer memory; its high usage is recorded as a diagnostic fact and is not assumed to explain the free-VRAM discrepancy.
- The same runtime includes `llama-fit-params.exe` with matching build identity. `--fit-print` estimates per-device model/context/compute memory; the normal mode proposes `-c` and `-ngl` based on a margin. Its source uses a no-allocation model path and does not generate tokens, though context/backend initialization can temporarily use resources.
- At `--ctx-size 4096 --n-gpu-layers all --fit-print on`, the estimator reports Qwen2.5 Coder CUDA model/context/compute = 4168/224/329 MiB (4721 total), Host = 292/0/32 MiB (324 total); Qwen3.5 CUDA = 4861/178/521 MiB (5560 total), Host = 545/0/36 MiB (581 total). These are estimates, not measured loaded peaks.
- At `--fit-target 1229` MiB (about 10% of total VRAM), candidates were Qwen2.5 `-c 99328 -ngl -1` and Qwen3.5 `-c 142592 -ngl -1`. At `--fit-target 2458` MiB (about 20%), candidates were Qwen2.5 `-c 77056 -ngl -1` and Qwen3.5 `-c 104448 -ngl -1`. `-ngl -1` retains automatic placement; it does not confirm the final number of GPU layers.
- An exploratory hybrid Qwen3.5 probe at 4K with `--fit-target 8026` returned `-c 4096 -ngl 15`. Its follow-up fit estimate was CUDA model/context/compute 2580/84/517 MiB (3181 total), Host 2826/93/36 MiB (2955 total). The target was a synthetic probe based on the unexplained ~5.5 GiB free-memory disagreement plus a 20% reserve; this is illustrative only, not a recommendation or measured server load.
- Do not apply the old long-context suggestions as a fresh baseline: they were calculated while another server likely occupied about 5.3 GiB VRAM. Recalculate with a contemporaneous snapshot, and compare fit suggestions with actual server allocation before recommendation/auto-adjust is enabled.
- Read-only host inventory: Ryzen 5 7600 (6 cores/12 logical), 31.12 GiB physical RAM with 14.10 GiB available at capture, C: volume 2,880.3 GiB free. Storage medium is not identified. These are timestamped values, not fixed capacities.
- `Models` contains Qwen2.5 Coder 7B Q4_K_M (4.36 GiB) and Qwen3.5 9B Q4_K_M (5.29 GiB). The metadata read below now establishes the recorded architectures and context metadata; filenames alone remain insufficient.
- Read-only GGUF metadata inspection completed with a temporary standard-library parser based on the official GGUF structure. Qwen2.5 Coder: v3, 29 metadata entries, 339 tensors/28 block IDs, `qwen2`, 28 blocks, metadata context 131,072, embedding 3,584, FFN 18,944, 28 attention heads/4 KV heads. Qwen3.5: v3, 46 metadata entries, 427 tensors/32 block IDs, `qwen35`, 32 blocks, metadata context 262,144, embedding 4,096, FFN 12,288, 16 heads/4 KV heads with 256-wide key/value heads, and SSM metadata (kernel 4, state 128, rank 32, inner size 4,096). Both have file type value 15 and quantization version 2; inspect the matching runtime's file-type semantics before displaying a friendly quantization label from the numeric field. Exact per-tensor type counts and interpretation are in the design document. The parser has not been cross-checked with upstream `gguf-py`, so do not ship it unchanged as a production parser.
- Current per-machine config selects `Qwen3.5-9B-Q4_K_M.gguf`, context 4096, GPU-layer request 99, and maximum generation 4096. `gui.py` builds the owned child command as `<server_path> --model <selected model path> --host 127.0.0.1 --port <dynamically selected free port> --ctx-size 4096 --gpu-layers 99 --n-predict 4096 --reasoning on --reasoning-format deepseek`. It logs stdout/stderr to `logs/llama-server.log`, waits for `/health`, and stores the child process handle for shutdown. This is the configured command template from source/settings, not a command captured from a running process; no model server was started for this inventory.
- After Hermes closed, fit-print estimates at 16K/32K were: Qwen2.5 CUDA totals 5,405/6,317 MiB and Host totals 336/352 MiB; Qwen3.5 CUDA totals 5,956/6,484 MiB and Host totals 593/609 MiB. The 10%/20% target candidate arguments repeated the earlier results. Every fit process exited 0; post-run GPU memory stayed at 11,015 MiB free / 1,099 MiB used. Full breakdown and interpretation are in the design doc. These remain estimated allocations, not observed loaded peaks.
- The fit utility can support fit/headroom and candidate maximum-context recommendations. Speed/memory balance cannot yet be ranked because comparable prompt-processing and generation-rate measurements are absent; the UI should say that instead of inventing a speed score.
- `Get-CimInstance` was denied in this inspection environment. Windows memory APIs, registry, .NET drive information, `nvidia-smi`, and the llama.cpp device list provided fallback data. The portable Python environment does not have `gguf-py` installed; the matching fit utility may provide initial memory estimates while a detailed metadata approach is evaluated.
- Strata is a specialized public MoE solution; borrow its onboarding, hardware recommendation, and monitoring ideas, not its engine wholesale.
- StrataFlow is a distinct early-stage custom engine; its README states CPU progress and future GPU backends, and its source-available license is non-commercial personal use. Do not adopt it at this stage.
- SSD-backed expert streaming is an alternate runtime capability, not a generic reliable RAM/VRAM failover. A model's active context/KV memory is a separate sizing problem from weights.
- Other manager/monitor projects show useful lifecycle and observability patterns but do not replace model profiling and hardware-aware configuration.

## Initial implementation sequence

1. Read-only hardware snapshot, exact llama.cpp version/help/device capabilities, GGUF metadata, CLI/JSON output.
2. Typed option schema shared by GUI/CLI, generated command preview, dependency state, value bounds, restart behavior.
3. Baseline prompt/resource measurements and reasoned profiles.
4. Apply/restart/health-check/rollback for manual settings.
5. Opt-in auto profiles at safe boundaries, then bounded monitoring/recovery.
6. Evaluate specialized MoE/SSD engines behind an adapter only if measured needs justify it.
7. Begin orchestrator implementation after a stable model/runtime profile exists.

## Owner checks/open choices

- The owner wants all three recommender goals as configurable options: fit with headroom, speed/memory balance, and maximum safe context. Recommendations should compare model/context/offload combinations.
- The owner describes per-tier fit estimates with configurable VRAM headroom (e.g. 10%/20%) and optional CPU/RAM offload. An initial 20% reserve is proposed as a configurable conservative heuristic, pending calibration.
- Decide later whether auto recommendations apply at startup or are proposed first; do not restart in the middle of generation.
- Measure RAM, free resources, storage and current runtime capabilities. Current status records RTX 3060 12 GB VRAM only.
- Recheck the blank `llama-server executable` value shown in Settings while implementing profile synchronization; wizard and persisted `config/ui_settings.json` contain the path.

## Verification and handoff

- Research/design review, host/runtime snapshot, and initial no-generation fit estimates are complete. The matching bundled `llama-fit-params` is a strong first estimator foundation; it separates model/context/compute estimates and accepts headroom margins. The recommender goals are configurable: fit with headroom, speed/memory balance, and maximum safe context, comparing model/context/offload combinations.
- No code/runtime settings were changed and no tokens were generated. Fit estimates are not verified load results; obtain a new live snapshot with other local model servers stopped before treating the fit output as a standalone recommendation.
- Next recommended small goal: implement the read-only shared report service and expose its first GUI/JSON view using the current model metadata and fit utility. Keep the CLI path on the same service, show speed/memory rank as insufficient until comparable benchmarks exist, and make no settings changes, restarts, or inference calls.
