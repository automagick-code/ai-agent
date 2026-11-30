# Model Runtime and Resource Management Design

**Status:** Hardware/model scanning, model profiles, the executable-driven option catalog, typed option overrides, and command preview are implemented on **Model & server**. Goal-based automatic adjustment and validated apply/restart/rollback remain in progress.

**Updated:** 2026-11-26
**Owner priority:** Make the selected local model and its server load reliably, use available hardware effectively, and expose understandable settings before implementing the agent/task loop.

## Goal

Build a model-runtime subsystem that can explain what a GGUF contains, what the installed llama.cpp executable can accept, what this computer can supply, and why a particular launch profile is recommended. The same typed configuration must drive the GUI, CLI, server command, validation, diagnostics, and documentation.

The near-term goal is not “use every resource at any cost.” It is a repeatable, measured, safe profile for each model and machine. Advanced CPU/RAM/GPU/SSD movement remains an extensible capability, with experimental engines isolated behind a runtime adapter.

## Corrected product direction (owner clarification, 2026-11-26)

The primary settings workspace is **Model & server**. The hardware inventory and capacity calculation are controls on that same page, beside model selection and launch settings. Do not make the report a separate settings destination or treat a report-only page as the feature completion criterion.

When a `.gguf` model is first discovered in the configured model folder, read its metadata once and cache a versioned profile keyed by file identity (path, size, modified time) and parser version. Refresh that profile if the file changes or the user requests a rescan. Show the selected model's metadata in the model/server page.

The page should have three related parts:

1. **Model library and profile:** model discovery/selection; cached metadata, context ceiling, architecture/quantization details and profile freshness.
2. **Hardware goal and budget:** live free GPU VRAM, host RAM, and disk observations; a goal such as GPU-only with an explicit headroom percentage, GPU plus CPU/RAM, or a bounded host-memory budget. The owner wants “use all available RAM” and “use up to N GiB” as configurable budget modes.
3. **Complete llama-server option catalog:** enumerate every option supported by the *selected executable's* `--help`, including options that are read-only/action-only or not applicable to this model/backend. Show those in their proper state (available, unsupported, action-only, or disabled with a reason). Group by model loading and placement, context/KV cache, CPU, GPU/device split, memory/mmap, runtime behavior, networking/API, logging, and other options. Tooltips should explain behavior and constraints. Keep raw help text and option provenance available for diagnostics.

Every editable option must map through one typed schema to: its exact server flag, value kind, allowed values or validated range when known, default, help/tooltip, dependencies, applicability, memory effects if understood, and whether changing it requires restarting the owned server. Do not invent a minimum/maximum when llama.cpp does not publish one; show the runtime's own constraints or mark the range as unknown. The selected executable is the authority for support; upstream documentation is explanatory and versioned independently.

The owner wants a user-selected capacity goal to **automatically adjust all applicable settings that the current runtime can adjust** toward the requested budget. For example: GPU-only plus 10% VRAM headroom; or GPU and CPU placement with a user-selected host-RAM budget. Before applying, show the chosen values, memory estimates by tier, uncertainty, and the exact command preview. Applying a changed launch profile restarts only this app's server, waits for health/readiness, reports the effective startup values, and rolls back to the last-known-good profile if it fails.

Do not imply that llama.cpp provides a hard generic RAM budget or SSD failover. GPU layer placement, CPU/MoE placement, cache types, context, and `--fit` targets are actual controls. `--fit` adjusts arguments that remain unset, so explicit values can constrain its choices. `--load-mode`/`--lazy-mode` and mmap change loading/page-residency behavior but do not create a predictable SSD memory tier or guarantee a RAM cap. Memory budgets therefore need honest estimated/soft-limit labels unless a runtime option truly enforces them. The exact bundled binary's `--help` and load logs must be inspected before any option is presented as supported. The official [llama.cpp server option reference](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) documents these option families and the `--fit` behavior; this app should additionally capture the local executable's help because supported flags vary by build.

The report remains an estimate-only backend/probe foundation. Capacity controls are under Model & server, model header profiles are cached on discovery, and the configured executable's 268 current help options are visible/searchable there. Typed draft editors validate and persist overrides and provide a side-effect-free command preview. Goal-driven adjustment, explicit applicability/dependency states, and controlled apply/rollback remain future work.

## Small implementation sequence for the corrected direction

1. Fix probe presentation and process launching: helper executables must run with Windows console windows suppressed; missing human-facing values should render as “Unavailable” or “Not set,” while machine-readable JSON may retain `null` with a reason.
2. Move the hardware goal/capacity control into **Model & server** and remove its separate settings tab.
3. Build a cached, model-on-discovery GGUF profile and an exact per-executable option catalog from `llama-server --help`/`--version`. Mark action-only options separately from server configuration flags.
4. Render all discovered options in searchable/grouped advanced settings with help, choices/ranges, default, applicability, dependency state, and restart policy.
5. Implement goal/budget recommendation as a preview that changes the typed settings profile and generated command; validate GPU-only and GPU+RAM cases against `llama-fit-params` and actual supported flags.
6. Add apply/restart/readiness/rollback as its own goal after previews and candidate estimates are trustworthy. Add measured profile calibration later; estimates alone must never be described as guaranteed fits.

## Core concepts to keep separate

- **Model weights:** the model's parameters. Their memory requirement depends on parameter count, quantization, tensors/buffers, and runtime overhead. A bigger model can improve capability but consumes more memory and often runs slower.
- **Context window:** the maximum active token sequence supported by the model/runtime. Actual context can be constrained by model metadata/training configuration, runtime settings, and available memory. The attention KV cache grows with active context and parallel sequences, so context competes with weight/runtime memory.
- **Host RAM and GPU VRAM:** distinct memory pools on this NVIDIA PC. CPU execution/offload can make more weights fit in RAM, but may reduce token speed. The actual CUDA build's placement and load logs must be measured.
- **SSD:** persistent, much slower storage. Memory mapping and page-backed model files are not the same as a designed, predictable RAM/VRAM tier. Selective SSD streaming can be useful for sparse Mixture-of-Experts weights, but must be provided by a compatible inference engine and benchmarked. Treat it as an optional alternate backend, not generic “memory failover.”
- **Reasoning effort:** a per-request generation choice. It does not tune model loading, hardware allocation, or context size.

The current machine record lists an RTX 3060 with 12 GB VRAM. System RAM, free headroom, storage details, and the exact installed runtime capabilities must be re-detected instead of assumed.

## Approximation and headroom model

The estimator must be useful before a full benchmark, but must label a prediction as an estimate rather than a guarantee. It must support three user-selectable recommendation goals: **fit with headroom**, **speed/memory balance**, and **maximum safe context**. It must not claim a precise token/second rate or model quality without comparable measurements.

The owner's concrete example is a 32 GB RAM / 12 GB VRAM PC: ask for a target such as **VRAM-first**, choose an oops/headroom percentage (for example 10% or 20%), then estimate whether a selected model at a selected context fits. If CPU/RAM offload is enabled, show a separate hybrid profile and its larger host-RAM use and likely speed cost. Recommend model/quant/context/profile combinations instead of presenting a single unexplained “maximum.”

### Inputs and estimates

For each candidate `(model, server build, context, parallel slots, GPU/CPU placement, cache/batch options)` calculate or collect separate per-device budgets. **Do not add VRAM and RAM into one undifferentiated capacity number.** A VRAM-first profile caps GPU use at the selected target; a hybrid profile has a GPU cap and a separate host-RAM cap. Any future SSD-tier profile is available only for a runtime/model that actually supports streaming from disk.

- **Weights:** use GGUF tensor index sizes and tensor names to sum non-layer tensors and each layer's tensors. Do not assume every layer is identical or estimate GPU memory as file-size × layer fraction when metadata can give a better partition. Include quantization/tensor types and alignment where known.
- **KV cache:** when architecture metadata provides the dimensions, estimate bytes/token from attention layer count, KV heads, head dimension, K/V cache types, active context, and parallel sequence count. Hybrid architectures can have different attention layouts; mark the result low-confidence unless their layout is understood or runtime logs calibrate it.
- **Runtime overhead:** include CUDA context, compute graph/work buffers, batching, multimodal components, and allocator overhead. Initially represent this as a conservative range calibrated from load logs and measured peaks for the same runtime build/backend, not a made-up constant.
- **RAM:** separate CPU-resident weights and host buffers from mmap/page cache and KV/compute allocations. Windows file cache is reclaimable and must not be counted as stable free RAM.
- **Available capacity:** sample free GPU memory, free physical RAM, current process/server use, and other process use immediately before recommendation/load. Snapshot source and timestamp. If sources disagree, widen the uncertainty and do not automatically apply an aggressive profile.
- **Disk:** report model size and free disk. Do not count free SSD bytes as if they were fast memory; only an engine with a measured streaming path may use SSD as an execution tier.

The first-order budget per tier is:

```text
estimated peak = weights assigned to tier + KV cache on tier
                 + runtime/work buffers + other observed app use
usable budget = detected free capacity - safety reserve
```

Report per-tier ranges for peak and usable capacity plus a fit band: **likely fits**, **near limit**, **unlikely to fit**, or **unknown**. Let the owner choose a reserve percentage (initial examples: 10% or 20%; custom value can come later). With 12 GiB total VRAM, 10% headroom gives a theoretical cap of 10.8 GiB and 20% gives 9.6 GiB, before accounting for other apps and uncertainty. Actual free VRAM can make the effective cap lower. A conservative 20% starting policy is proposed until estimates are calibrated against real loads, but this is a configurable heuristic, not a proven optimum. The recommendation should identify every input that is estimated, measured, unavailable, or conflicting.

The initial UI can compare rows/cards such as **VRAM-first · model A · Q4 · 4K context**, **VRAM-first · model A · Q4 · 8K context**, and **GPU + RAM offload · model A · Q4 · 8K context**. Each row should show estimated peak/free-after-reserve per tier, offload settings, an expected speed class only if comparable measurements support it, and confidence. The names and values are examples; do not show real recommendations until metadata and measurements support them.

### Calibration and useful “headway”

The bundled runtime already includes `llama-fit-params.exe`, at the same build/commit as `llama-server.exe`. Use it as the first sizing engine instead of reimplementing tensor/KV formulas:

- `llama-fit-params.exe --model <file> --ctx-size <tokens> --n-gpu-layers all --fit-print on` emits a per-device estimated model/context/compute memory breakdown for a proposed configuration.
- `llama-fit-params.exe --model <file> --fit-target <MiB>` emits candidate `-c` and `-ngl` values for a requested per-device free-memory margin.
- The tool's source uses a no-allocation model load path and does not run generation. It still initializes the backend/context to calculate a breakdown, so it may temporarily use GPU/host resources. Run it as an explicit report/profile operation, not every UI refresh.
- Always pass the exact app-selected model and the same context/cache/batch/slot inputs. Save the tool version, arguments, stdout/stderr, timestamp, and a fresh resource snapshot with the result.
- The returned `-ngl -1` means the fitter retained the build's automatic GPU-layer setting; it is not a measured per-process layer count. Confirm effective placement from the eventual server startup log.

For this host, 10% and 20% of the detected 12,287 MiB VRAM map to `--fit-target 1229` and `--fit-target 2458` MiB, respectively. These are candidate margins only; the earlier free-memory readings disagreed by about 5.5 GiB while another local llama-server was likely using VRAM. The old output is low-confidence as a standalone profile; rerun the estimator alongside a fresh occupancy snapshot before applying a recommendation.

The read-only report keeps llama.cpp and `nvidia-smi` free-memory observations separately. On this single-GPU build, when NVIDIA reports less free VRAM, the candidate `--fit-target` margin adds `max(0, llama.cpp CUDA free - nvidia-smi free)` to the selected reserve. This tells the fitter to budget conservatively for VRAM occupied outside its own memory view. The adjustment is shown in every candidate and is not attributed to a specific process. The current correction is one-GPU only; multi-GPU candidate margins need per-device adjustment before they are considered reliable.

An exploratory Qwen3.5 9B Q4_K_M hybrid probe at 4K context with `--fit-target 8026` returned `-c 4096 -ngl 15`. A follow-up `--fit-print` estimated CUDA model/context/compute at 2,580/84/517 MiB (3,181 total) and Host at 2,826/93/36 MiB (2,955 total). This illustrates that the matching tool can surface a GPU/host split. The target was an artificial probe combining the observed free-memory discrepancy with a 20% reserve; it is **not** a recommendation because the discrepancy is unresolved and actual loading was not measured.

1. Start with the matching bundled `llama-fit-params` estimator; keep detailed GGUF metadata extraction separate for the UI model profile.
2. On a user-approved model load, record the runtime's own allocation/load messages, process peak RAM/VRAM, chosen context/slots, and whether initialization succeeded.
3. Compare estimate with observed peak and keep a versioned calibration by runtime build, backend, model architecture/quantization, and major settings.
4. Use the worst observed under-estimate plus the owner's selected extra headroom as reserve. Keep a larger uncertainty band for new models/backends.
5. If feasible, search safe candidates (context, GPU layers, cache type, slots) and rank them by all three configurable goals: fit/headroom, speed/memory balance, and maximum safe context. Display the predicted margin and exact launch change.
6. After launch, compare prediction and measurement and update calibration. An estimate is never proof of fit; `/health`, model readiness, and actual memory telemetry remain the confirmation.

Only speed estimates from a closely matching measured profile should be shown as numbers. If model, quantization, prompt length, context, or backend differs materially, show “not enough comparable measurements” rather than extrapolating. Model quality cannot be inferred reliably from GGUF metadata; use the fixed prompt set and owner review. The three recommender goals may rank options differently, but all three should show the relevant memory estimate and fit confidence.

### Fit behavior and `--fit`

The current bundled build exposes `--fit`, but its help says it adjusts **unset** arguments to fit device memory. This app currently writes explicit GPU-layer and context values into its command. Therefore Auto mode must decide intentionally which settings remain unset for llama.cpp's fit logic and which remain explicit; passing `--fit` alongside hard-coded values is not equivalent to letting the runtime optimize everything. The app should show the final command and effective values reported by startup logs, and compare llama.cpp's choice with its own estimate. Exact behavior is specific to the installed build.

### Shared read-only recommendation report contract

The first implementation should produce a report object from one shared service. The GUI renders it as a comparison view; a future CLI renders the same object as text or JSON. Do not create independent GUI and CLI estimators. This first report is observational: it cannot save/apply settings, restart a server, launch inference, or terminate another model server.

Every report has a schema version and one capture timestamp, then these sections:

1. **Hardware snapshot:** CPU, physical RAM total/available, disk capacity/free bytes, and one entry per GPU. Keep CUDA/llama.cpp and NVIDIA/OS memory readings as separate sourced observations; do not average them or silently discard one. Record source, sample time, device identity, totals, used/free memory, utilization if available, and process-level allocations when visible. A process list with no rows means “not reported,” not zero use.
2. **Model profiles:** canonical path, file size, modification time, lightweight file identity, GGUF version, parser/version/status, model name, architecture, quantization metadata and tensor-type counts, metadata context limit, architecture dimensions relevant to memory, and any parser warnings. Cache metadata using file identity plus parser version; never hash multi-gigabyte weights on every launch just to identify a cached profile.
3. **Runtime profile:** exact server and fit-tool paths, version/build/commit, selected backend/devices, configured launch settings, generated command preview, supported-option catalog revision, and any inspection errors. “Not checked” differs from “unsupported.”
4. **Candidate estimates:** model, quantization, context, parallel slots, placement/offload, cache/batch choices, fit target/reserve, exact fitter arguments/output, and per-device model/context/compute/total estimates. Include external occupancy, usable-after-reserve estimate, fit band, and known conflict notes for each tier separately. Keep an absent RAM or VRAM estimate null with a reason; never present it as zero.
5. **Goal result:** one of `fit_headroom`, `speed_memory`, or `maximum_safe_context`, plus ranked candidates only when the evidence supports that ranking. Fit/headroom uses the selected reserve and limits each tier independently. Maximum context is bounded by the model metadata, supported runtime range, owner ceiling, and per-tier estimate. Speed/memory uses comparable measured prompt-processing and generation performance; before those measurements exist, return `insufficient_measurements` for speed rank while still showing the memory comparison.
6. **Confidence and provenance:** every displayed value is tagged `configured`, `metadata`, `measured`, `estimated`, `inferred`, or `unavailable`, with its source and time. Confidence is `high`, `medium`, `low`, or `unknown` with concrete reasons (for example, conflicting free-memory probes, parser not cross-checked, or no matching benchmark), never an unexplained score.

Illustrative shape (field names are a starting contract, not a shipped API):

```json
{
  "schema_version": 1,
  "captured_at": "<timestamp>",
  "goal": "fit_headroom",
  "hardware": {"gpus": [{"device": "CUDA0", "observations": []}]},
  "runtime": {"build": "<exact build>", "backend": "CUDA"},
  "models": [{"path": "<GGUF>", "architecture": "<from metadata>"}],
  "candidates": [{
    "context": 4096,
    "reserve_percent": 20,
    "device_estimates": [],
    "fit_band": "unknown",
    "speed_measurement": null,
    "provenance": [],
    "warnings": []
  }],
  "status": "estimate_only",
  "apply_action": "none"
}
```

The initial display should compare candidate rows with the chosen goal, per-tier estimated totals and remaining margin, exact proposed launch changes, fit band, confidence reasons, and data source/time. Keep **why** a candidate ranks first beside the result. If measured speed is unavailable, show that gap in the speed/memory view rather than fabricating a speed class. The report should refresh on explicit request or relevant selection change, not continuously run the fit utility on every UI poll. Auto Adjust remains off and has no authority until a later goal implements validated apply/restart/rollback behavior.

### Policy for headroom and recovery

- Keep a reserved amount for the OS, display/driver, other applications, CUDA/runtime buffers, and measurement error.
- A user-selected VRAM headroom percentage defines a ceiling against total device capacity; current free VRAM can lower the amount available further. RAM offload has its own headroom and does not raise the VRAM ceiling.
- Do not use current free memory as a permanent hardware capacity; it changes while other applications run.
- If free-memory probes disagree (as the initial snapshot below did for VRAM), do not auto-load using the optimistic reading. Prefer process/load telemetry and observed peaks, show the discrepancy, and lower confidence.
- Do not change allocations or restart mid-generation. Apply profiles at startup, a model switch, or an idle boundary; on a confirmed failure, capture evidence and use at most one validated fallback.

## Initial read-only inventory

Captured 2026-11-26 before loading a model for this task:

| Component | Observation | Source and limit |
|---|---|---|
| CPU | AMD Ryzen 5 7600 6-Core Processor; 12 logical processors | Windows registry/portable Python; physical core count shown in the CPU name |
| Host RAM | 31.12 GiB total; 14.10 GiB available at capture | Windows `GlobalMemoryStatusEx`; changes over time |
| GPU | NVIDIA GeForce RTX 3060; 12,287 MiB reported by CUDA device enumeration | Exact bundled llama-server `--list-devices` |
| GPU free memory | CUDA device enumeration reported 11,253 MiB free; a nearby `nvidia-smi` sample reported 5,656 MiB free and 13% GPU utilization | Initial discrepancy is likely explained by another model server using VRAM; see owner-supplied Task Manager evidence below |
| Driver | 621.24 reported in the same `nvidia-smi` sample | Driver version as exposed by this tool |
| C: volume | 2,880.3 GiB free of 3,724.9 GiB | Windows .NET drive query; SSD/HDD type not detected |
| Local GGUF files | `qwen2.5-coder-7b-instruct-q4_k_m.gguf` 4.36 GiB; `Qwen3.5-9B-Q4_K_M.gguf` 5.29 GiB | File sizes plus parsed GGUF identity/architecture fields below |

The owner later supplied a Task Manager Details screenshot captured while their separate Hermes agent was still running. It showed one `llama-server.exe` using 5,549,028 K dedicated GPU memory (about 5,419 MiB / 5.29 GiB) and a second `llama-server.exe` using 24 K. The larger allocation closely matches the earlier ~5.5 GiB gap and is likely Hermes' server, based on timing and owner context; the screenshot did not include command lines, so ownership is inferred. Re-sample with other servers stopped to establish a clean baseline. Recommendations must use live free capacity and external GPU occupancy rather than assuming this app owns the whole device.

### Parsed GGUF metadata (read-only)

The two local files were read with a temporary standard-library parser following the GGUF header, metadata value, and tensor-descriptor layout. No model weights were loaded for inference and no package or project code was added. Selected fields:

| File | Metadata identity | Architecture fields | Tensor inventory |
|---|---|---|---|
| `qwen2.5-coder-7b-instruct-q4_k_m.gguf` | GGUF v3; 29 metadata entries; name `Qwen2.5 Coder 7B Instruct GGUF`; size label `7B`; tokenizer metadata and chat template present | architecture `qwen2`; 28 blocks; metadata context length 131,072; embedding 3,584; FFN 18,944; 28 attention heads / 4 KV heads | 339 tensors across 28 block IDs; types: 169 Q4_K (type 12), 141 F32 (type 0), 29 Q6_K (type 14) |
| `Qwen3.5-9B-Q4_K_M.gguf` | GGUF v3; 46 metadata entries; name `Qwen3.5-9B`; size label `9B`; quantized by Unsloth; license metadata `apache-2.0`; tokenizer metadata and chat template present | architecture `qwen35`; 32 blocks; metadata context length 262,144; embedding 4,096; FFN 12,288; 16 attention heads / 4 KV heads; key/value head lengths 256; state-space fields include convolution kernel 4, state size 128, time-step rank 32, inner size 4,096 | 427 tensors across 32 block IDs; types: 177 F32 (type 0), 132 Q4_K (type 12), 48 Q5_K (type 13), 48 Q8_0 (type 8), 22 Q6_K (type 14) |

Tensor type IDs above map to the named types in the official ggml header. The GGUF `context_length` values are model metadata, not a recommendation to allocate that much context; actual safe context remains dependent on runtime memory estimates, model behavior, external GPU occupancy, and eventual measured loads. Qwen3.5 exposes both attention and state-space metadata; keep its memory estimate tied to the matching llama.cpp fit tool and later load measurements instead of applying a generic attention-only KV formula. The temporary parser has not been cross-checked against upstream `gguf-py`; if metadata parsing becomes a shipped feature, compare against the official utility or adopt a deliberately maintained parser.

### First `llama-fit-params` estimates

Captured 2026-11-26 with the bundled build, `--ctx-size 4096 --n-gpu-layers all --fit-print on`. These are calculated MiB, not observed load peaks:

| Model | Device | Model MiB | Context MiB | Compute MiB | Estimated total MiB |
|---|---|---:|---:|---:|---:|
| Qwen2.5 Coder 7B Q4_K_M | CUDA0 | 4,168 | 224 | 329 | 4,721 |
| Qwen2.5 Coder 7B Q4_K_M | Host | 292 | 0 | 32 | 324 |
| Qwen3.5 9B Q4_K_M | CUDA0 | 4,861 | 178 | 521 | 5,560 |
| Qwen3.5 9B Q4_K_M | Host | 545 | 0 | 36 | 581 |

### Context-size fit estimates

After Hermes was closed, the matching fit utility was rerun at 4K, 16K, and 32K contexts. The 4K rows are above; additional outputs were:

| Model | Context | Device | Model MiB | Context MiB | Compute MiB | Estimated device total MiB |
|---|---:|---|---:|---:|---:|---:|
| Qwen2.5 Coder 7B Q4_K_M | 16K | CUDA0 | 4,168 | 896 | 341 | 5,405 |
| Qwen2.5 Coder 7B Q4_K_M | 16K | Host | 292 | 0 | 44 | 336 |
| Qwen2.5 Coder 7B Q4_K_M | 32K | CUDA0 | 4,168 | 1,792 | 357 | 6,317 |
| Qwen2.5 Coder 7B Q4_K_M | 32K | Host | 292 | 0 | 60 | 352 |
| Qwen3.5 9B Q4_K_M | 16K | CUDA0 | 4,861 | 562 | 533 | 5,956 |
| Qwen3.5 9B Q4_K_M | 16K | Host | 545 | 0 | 48 | 593 |
| Qwen3.5 9B Q4_K_M | 32K | CUDA0 | 4,861 | 1,074 | 549 | 6,484 |
| Qwen3.5 9B Q4_K_M | 32K | Host | 545 | 0 | 64 | 609 |

Each fit invocation exited successfully. A post-run `nvidia-smi` sample remained at 11,015 MiB free / 1,099 MiB used, so these short report runs did not leave a persistent model allocation. At 10%/20% target margins, the fit utility repeated the same candidates as before: Qwen2.5 `-c 99328 -ngl -1` / `-c 77056 -ngl -1`; Qwen3.5 `-c 142592 -ngl -1` / `-c 104448 -ngl -1`. Those contexts are below the files' recorded metadata limits (131,072 and 262,144), respectively, but still are predictions rather than tested stable contexts. `-ngl -1` remains automatic placement, not an observed layer count.

This establishes a useful fit/headroom estimate and a first maximum-context search space. It does not rank the speed/memory-balance goal: there is no comparable tokens/second or prompt-processing benchmark yet. Keep that goal explicitly “not enough measured data” until a repeatable owner-approved performance run is recorded.

The fit utility also produced these candidate arguments using its current CUDA memory view:

| Model | `--fit-target` 1229 MiB (about 10% total VRAM) | `--fit-target` 2458 MiB (about 20%) |
|---|---:|---:|
| Qwen2.5 Coder 7B Q4_K_M | `-c 99328 -ngl -1` | `-c 77056 -ngl -1` |
| Qwen3.5 9B Q4_K_M | `-c 142592 -ngl -1` | `-c 104448 -ngl -1` |

These are llama.cpp fit suggestions, not approved settings. In particular, the fit process reports 11,253 MiB CUDA free while `nvidia-smi` reports about 5,684 MiB free. Do not present the high-context candidates as safe or apply them automatically until live headroom/source behavior is resolved and a real load confirms the prediction. They also do not predict speed or quality.

`Get-CimInstance` was unavailable to this inspection process, so the inventory used Windows memory APIs, the registry, .NET drive data, `nvidia-smi`, and the llama.cpp device list. The portable Python environment does not currently have `gguf-py` installed, so neither model's GGUF metadata has been parsed yet. Do not infer model architecture, per-layer sizes, trained context, or MoE status from the filenames.

## Research findings (2026-11-26)

### 1. llama.cpp is the correct first runtime to optimize

The official llama.cpp server exposes useful controls already: `--fit` can adjust unset arguments to fit available device memory; `--n-gpu-layers` supports auto/all/numeric placement; context and KV-cache types are configurable; CPU placement exists for dense FFN and MoE weights; MoE cache controls exist; and loading modes include mmap/lazy behavior. The exact flags vary by build, so the app must inspect and record its bundled executable's version/help/device list rather than assume current upstream support. `--fit` is a promising first auto-fit capability if the bundled build supports it and its effects can be surfaced. See [server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) and [multi-GPU guidance](https://github.com/ggml-org/llama.cpp/blob/master/docs/multi-gpu.md).

The official `gguf_dump.py` tool emits GGUF metadata, including JSON. It can inform a normalized model profile, but unknown metadata should be preserved and model-specific fields treated as optional. See [GGUF metadata dump tool](https://github.com/ggml-org/llama.cpp/blob/master/gguf-py/gguf/scripts/gguf_dump.py).

### 2. Strata is relevant as a reference, not a drop-in engine

The public [gogelabs/strata project](https://github.com/gogelabs/strata) describes a purpose-built setup for Qwen3.8-Flash-Next, a large MoE model. It recommends model variants based on installed RAM and describes experts distributed across GPU, RAM, and CPU, with an SSD lookup table. Its setup also asks about model size and context, and its UI monitors hardware. The README says Strata itself is MIT licensed, while components and model weights have their own licenses. This is a useful reference for hardware-aware onboarding, model-size recommendations, memory tiers, and visible monitoring. Its model/runtime specialization means it should not be assumed to support arbitrary GGUFs or the current Qwen3.5 9B model.

### 3. StrataFlow is a separate, experimental engine

[Coaade StrataFlow](https://github.com/Coaade-Inc/strataflow) is not the same project as Strata. It proposes MoE expert streaming among VRAM, RAM, and SSD, with a custom loader/forward pass built over ggml. Its README says CPU paths and small/real Mixtral cases are verified while GPU backends are still to come; it also says real large-MoE throughput is still being measured. Its source-available license is free for personal, non-commercial use, not an OSI open-source license. It is a research reference only for this project until GPU support, target-model compatibility, correctness, performance, and licensing are independently resolved. Do not copy it into the app as a dependency now.

### 4. Other projects solve narrower management problems

- [llama-swap](https://github.com/mostlygeek/llama-swap) is MIT-licensed process/model routing and on-demand server switching. It is useful lifecycle inspiration, but does not itself choose safe hardware settings for a GGUF.
- [llama.cpp-manager](https://github.com/etworker/llama.cpp-manager) demonstrates a UI for multiple llama.cpp instances, GPU/CPU/RAM monitoring, health checks, and crash restart. It is a reference for management features, not a reason to replace the current single app-owned server.
- [llama-monitor](https://github.com/Victor-Loos/llama-monitor) shows a separate metrics dashboard for llama.cpp slots and hardware. It illustrates observability, but its own server-flag and sidecar requirements must be checked before reuse.
- [MoE-Infinity](https://github.com/EfficientMoE/MoE-Infinity) explores host/SSD expert offload with a Hugging Face/PyTorch-compatible serving stack. That is a substantially different runtime/dependency direction from this app's portable llama.cpp/CUDA server.

**Conclusion:** do not integrate a manager or specialized engine wholesale yet. Reuse llama.cpp as the inference engine, borrow UI/telemetry patterns, and keep a provider/runtime adapter seam so a specialized MoE engine can be evaluated later without entangling chat, profiles, or task state.

## Proposed architecture

### A. Runtime capability snapshot

On explicit refresh and at app startup, collect a timestamped, inspectable snapshot:

- OS and architecture; CPU model and logical/physical core count where available.
- Total/free RAM and current process memory.
- GPU names, backend, total/free VRAM, driver/runtime information and current utilization where an available probe supports it.
- Disk free space and model location; optionally storage type/read-rate where reliable.
- llama-server path, version/build identity, `--help` capabilities, `--list-devices` output, health endpoint, and startup/load log summary.

Prefer the exact runtime's device list and startup logs as evidence of what llama.cpp can use. Add optional platform probes (for example `nvidia-smi` for NVIDIA telemetry) behind independently testable adapters. A missing telemetry tool must degrade the display to “unavailable,” not fail model startup. Store raw probe output for diagnosis and normalized values for recommendations. The app's CLI should expose the same report as JSON and readable text.

### B. GGUF model profile

When a model is added/selected, inspect metadata without loading inference weights when feasible. Record:

- path, file size, GGUF version, model name/architecture, quantization/file type, tensor inventory summary;
- parameter/layer/embedding/head counts when present;
- trained context and RoPE-related fields when present;
- MoE expert count/active experts when present;
- tokenizer/chat-template and modality metadata when present;
- metadata source, inspection timestamp, runtime/parser version, and warnings for fields that could not be read.

Keep the raw metadata alongside normalized known fields. Unknown architectures and missing keys remain visible; never fabricate a value. Profile identity should use file path/size/time plus metadata initially; compute a full content hash only on user request or when background cost is acceptable.

### C. Typed server option catalog

One registry is the source of truth for both CLI and GUI controls. Each option has:

- stable ID, visible label, category, exact CLI flag(s), type, default/source, allowed range or choices;
- short help/tooltip explaining what it changes, resource impact, and when to use it;
- supported runtime version/build, backend, model architecture, and dependency predicates;
- restart policy (`request`, `server restart`, `model reload`, or `app restart`), validation, and safe serialization;
- status (`supported`, `unsupported by this build`, `not applicable`, or `experimental`) and evidence.

Use `--help`/version/device probing to mark options actually supported by this executable, then cross-check against a maintained typed catalog. Do not try to infer all semantics by parsing help text alone. Unsupported/dependency-missing fields may be shown disabled with the reason. Organize basic/recommended controls separately from an Advanced searchable catalog. An explicit raw-arguments escape hatch may be considered later, but must show the generated command and preserve validation/diagnostic capture.

Potential option families (only enable after checking the installed build): model path/alias, context, parallel slots, GPU device/layers/split, CPU thread counts, CPU FFN/MoE placement, MoE cache, flash attention, KV cache placement/types, batch sizes, mmap/lazy loading, fit/fit target, sampler defaults, and model-specific RoPE/vision options. Not every flag is safe or meaningful for every model.

### D. Profiles and recommendations

Persist a **hardware profile**, **model profile**, **selected settings**, **last-known-good launch profile**, and **measured result** separately. Recommendations must state the evidence and confidence, for example: “This build reports CUDA device X; the model is Y GiB; estimated free VRAM is Z; recommended GPU layers N with context C and one slot, reserving headroom H.” Distinguish estimates from measured values.

Offer the three configurable recommender goals the owner requested, rather than making users guess at dozens of flags:

- **Fit with headroom:** prioritize fitting the selected model/configuration within per-tier limits and the selected reserve; show alternatives when it does not fit.
- **Speed/memory balance:** rank configurations using comparable measured speed and per-tier memory pressure, while respecting the selected reserve.
- **Maximum safe context:** maximize context only within model metadata/runtime limits and the per-tier memory budget; never treat the fit utility's large context candidate as proof of stable operation.

Each goal should compare model/quantization/context/offload combinations and explain its ranking. Preserve **Manual** as a separate control mode for exact owner-selected values. Balanced/speed labels may be presentation presets later, but must not replace these three distinct recommendation goals.

An Auto Adjust toggle controls whether recommendations are applied automatically or presented for the owner to apply. Manual per-field overrides remain possible and show that they override Auto. Never silently overwrite a saved manual profile.

### E. Live monitoring and recovery

Monitoring is observational first: process health, token rate, load time, GPU/VRAM, CPU, RAM, disk activity/free space, and server error/log state. Show unavailable data honestly. Define thresholds from measured baselines and keep a configurable reserve rather than trying to consume every byte.

A future adaptive loop should:

1. warn/avoid accepting new work when resource headroom is unsafe;
2. never restart during active generation just to chase telemetry;
3. apply a changed server profile at a safe boundary (idle/next request) or ask only where policy requires it;
4. on OOM/crash, capture diagnostics, try at most one documented fallback using the last-known-good profile, and stop retrying if it fails;
5. preserve chat/task state and report exactly which setting changed and why.

This avoids restart thrashing and makes recovery reviewable. A later owner setting can choose notify-only, automatic safe fallback, or ask-before-recovery.

### F. Alternate runtime seam for dynamic MoE/SSD

Define a runtime adapter around capabilities and lifecycle rather than hard-coding llama.cpp assumptions into the rest of the application. A later backend candidate must state supported architectures/formats, GPU backend, operating systems, memory tiers, API compatibility, model licensing, project license, validation evidence, throughput, prompt speed, and failure/recovery behavior.

The current GGUF should first be identified as dense or MoE from its metadata. SSD-streamed experts chiefly help sparse MoE architectures; this is not equivalent to adding SSD to generic dense-model RAM. For dense models, SSD-backed paging/streaming can become very slow because weight data is repeatedly needed. Longer context instead consumes KV-cache memory and must stay within model/context support. Persistent agent memory and the active context window should later be designed together: retrieval/summaries can avoid needing the entire lifetime of a task in one prompt.

## Phased implementation plan

### Phase 1 — inspect and profile, no automatic mutation

1. Capture the exact bundled llama-server version, help, device list, and current startup logs.
2. Inventory the actual machine (CPU, RAM, GPU/VRAM, driver, storage free space) through read-only probes.
3. Extract the current GGUF metadata and produce a human-readable/JSON model profile.
4. Add a read-only **Hardware & Model** report in the app and a matching CLI JSON/text command.
5. Define the typed option registry and cross-check it against the bundled executable; expose current controls with help, bounds, and restart labels. Keep values unchanged during this step.
6. Record a baseline matrix: load time, prompt processing rate, generation rate, peak RAM/VRAM, stable context, and a small quality/instruction-following prompt set. Keep runs repeatable (fixed prompt/model/profile/seed where supported).

**Exit gate:** inventory, model metadata, and exact runtime capability are visible and saved; the app can explain its current launch command; baseline can be repeated; no auto-reallocation is performed yet.

### Phase 2 — validated manual configuration and recommended profiles

1. Add catalog-driven values for supported flags, input validation/clamping, dependency-disabled fields, and generated command preview.
2. Add restart-required staging: Save applies a config atomically, restarts only the app-owned server, runs `/health` and model-readiness checks, and rolls back to the last-known-good settings if startup fails.
3. Add Balanced/Prefer speed/Fit larger model recommendations based on the measured inventory and baseline. Clearly separate recommendation from measured performance.
4. Add Auto Adjust as an opt-in policy that applies only a validated profile at startup/model switch or when idle. Show the reason for every adjustment.

**Exit gate:** GUI and CLI produce the same config; supported options apply; invalid/dependency-missing options are explained; failed restart restores the previous server config.

### Phase 3 — monitoring and bounded recovery

1. Add process/resource telemetry and a history view.
2. Define testable warning thresholds with conservative headroom.
3. Add no-more-than-one automatic fallback restart after a confirmed OOM/exit, only when no response is being generated, and preserve chat state.
4. Compare intervention policies (notify-only, automatic safe fallback, ask) with the owner before making one the default.

### Phase 4 — evaluate specialized memory-tier runtimes

1. Use model metadata to identify whether the desired next model is MoE and how large its dense trunk/expert set/KV cache are.
2. Benchmark the same workload on supported llama.cpp CPU/GPU/MoE cache settings first.
3. Evaluate Strata for its supported model(s), and separately review StrataFlow's license and unproven GPU path; do not treat either as a generic plugin.
4. Consider a new backend only if it delivers a needed fit/quality/latency outcome and passes model correctness, Windows/CUDA, packaging, license, and API-compatibility gates.

### Phase 5 — implement the model orchestration loop

Only after a known-good model/runtime profile is available, proceed to the existing long-horizon orchestration contract, persisted task state, execution tools, user feedback, and verification plan. Revisit actual context needs against memory retrieval rather than assuming “largest possible context” is the goal.

## Measurement and UI requirements

Every benchmark/profile should record model fingerprint, server build, settings, hardware snapshot, startup time, prompt tokens and processing time, generated tokens and generation time, peak/resident VRAM and RAM, context/slot count, errors, and qualitative outcome. Do not compare numbers across different quantizations, prompt lengths, context/slot settings, or backends without labeling the difference.

The settings GUI and CLI must both expose the same option catalog and help. Each setting shows its valid range/choices, current value/source, whether it is passable in this build, and whether applying it requires a restart. A generated command and last server log excerpt belong in diagnostics. Keep a reset-to-recommended and revert-to-last-known-good path.

## Decisions and recommendations still needing owner input

- **Recommendation:** first build read-only inventory/metadata/capability reporting, then test manual profiles; do not let Auto Adjust mutate settings until the report and baseline are trustworthy.
- **Recommendation:** keep llama.cpp/CUDA as the only supported runtime during Phases 1–3; use a runtime adapter so MoE engines can be tried later.
- **Recommendation:** define SSD as an optional specialized MoE streaming tier, not a generic memory fallback.
- Confirm which quality/speed goal is primary for the baseline: fastest responses, strongest instruction following, longest stable context, or a balanced profile.
- Confirm whether Auto Adjust should eventually apply at startup automatically or first present a recommendation. No automatic action during generation is proposed.
- The current hardware RAM amount/free headroom and SSD details need measurement; the existing status record only lists RTX 3060 12 GB VRAM.
- Pick a small fixed baseline prompt set covering simple response, instruction following, long-context retrieval, and reasoning. This is model/runtime evaluation, not the future agent task benchmark.

## Sources

- [Official llama.cpp server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
- [Official llama.cpp `llama-fit-params` source](https://github.com/ggml-org/llama.cpp/blob/master/tools/fit-params/fit-params.cpp)
- [Official llama.cpp fit implementation](https://github.com/ggml-org/llama.cpp/blob/master/common/fit.cpp)
- [Official llama.cpp multi-GPU and memory guidance](https://github.com/ggml-org/llama.cpp/blob/master/docs/multi-gpu.md)
- [Official GGUF metadata dump utility](https://github.com/ggml-org/llama.cpp/blob/master/gguf-py/gguf/scripts/gguf_dump.py)
- [Official GGUF format specification](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md)
- [Official ggml tensor type definitions](https://github.com/ggml-org/llama.cpp/blob/master/ggml/include/ggml.h)
- [Strata README](https://github.com/gogelabs/strata)
- [Strata MIT license](https://github.com/gogelabs/strata/blob/main/LICENSE)
- [StrataFlow README and status](https://github.com/Coaade-Inc/strataflow)
- [llama-swap README](https://github.com/mostlygeek/llama-swap)
- [llama.cpp-manager README](https://github.com/etworker/llama.cpp-manager)
- [llama-monitor README](https://github.com/Victor-Loos/llama-monitor)
- [MoE-Infinity README](https://github.com/EfficientMoE/MoE-Infinity)
