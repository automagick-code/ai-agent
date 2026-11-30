# Project status

Updated: 2026-11-30

## Implemented baseline

- `run.bat` starts the bundled portable Python with `pythonw.exe`, so the launcher does not need a visible command window.
- `gui.py` opens a browser-backed standalone window with Windows window controls, top app bar/menu, left chat sidebar, and integrated conversation surface.
- First launch shows the app shell, then opens a three-step llama-server setup wizard inside that same window. Completing it starts the selected model.
- Later launches automatically start the configured llama-server child process.
- Settings live inside the app. Model selection, cached GGUF header profiles, basic launch controls, and the read-only capacity calculation are grouped under **Model & server**; the separate **Hardware & model** destination was removed after owner feedback. Appearance and General sections are prepared for later options.
- The shared report backend remains estimate-only and available through CLI text/JSON (`main.py --report-resources`). **Model & server** displays the selected model's cached GGUF profile, capacity calculation, and a searchable catalog of every option parsed from the configured executable's `--help`. Typed draft controls validate and save supported overrides; a command preview shows the resulting launch command without starting inference. Budget-driven auto-adjustment, explicit applicability/dependency rules, and last-known-good rollback remain future work; see [`docs/MODEL_RUNTIME_AND_RESOURCES.md`](docs/MODEL_RUNTIME_AND_RESOURCES.md).
- Chat is integrated in the main window. Python streams completions from the app-owned llama.cpp server on loopback. Chat histories currently live in browser local storage.
- The composer contains a compact model picker and an expandable sparkle button for Off/Low/Medium/High reasoning effort. Model selection restarts the app-owned server; there is no ordinary Stop button.
- Chat streams model-emitted reasoning and final response separately. The server receives an explicit per-request thinking-token budget so reasoning is less likely to consume the entire response limit.
- The wizard can be closed without saving. Server details include a live health check, loopback address/port, process ID, executable, and log tail.
- Twenty standard-library no-model regression tests cover chat behavior, GGUF parsing/profile caching, llama.cpp option parsing/caching/validation, fit-output parsing, report composition, CLI JSON, GUI endpoints, Windows helper-process console suppression, same-page settings placement, command preview, and the screenshot regressions for null text and duplicate executable-field IDs.
- Closing the app window sends a best-effort close beacon; launcher shutdown stops the child server. The in-app menu has a Quit and stop command too.
- The launcher binds its services to loopback and records server output in `logs/llama-server.log`.
- `install_llama_runtime.ps1` restores a pinned official Windows x64 CUDA llama.cpp build and checks archive hashes and paths.
- The project defaults select the local Qwen3.5 9B GGUF, 4096 context, 99 requested GPU layers, and a 4096 maximum total generated tokens. The composer defaults to Low reasoning effort.

## Verification state

The owner reports that the redesigned chat UI loaded the model but did not return a visible answer. Inspection of the server log found a request that generated exactly 4,096 tokens in about 73.6 seconds and ended `truncated = 1`. The old UI waited for the full response, read only `message.content`, and showed no progress; server output indicated reasoning tokens consumed the generation ceiling. The repair adds streamed `reasoning_content`/`content`, request-level effort budgets, and diagnostics. This repair still needs an owner-run low-effort prompt and close-to-stop check.

The read-only resource report was exercised through the bundled Python CLI with no inference. It found both local GGUFs, produced 4K/8K/16K/32K estimates and headroom candidates, and classified the selected Qwen3.5 estimates as likely fits on the captured low-occupancy snapshot. Overall confidence remains low because fit estimates have not been validated against model loads and the built-in metadata parser is not yet cross-checked with upstream `gguf-py`. The GUI route is covered by a mocked endpoint test; owner visual review remains pending.

No model inference was run during this settings work. Python compilation, embedded JavaScript syntax validation, and the twenty standard-library tests are separate from live model/GPU behavior and visual UI review.

## Partial or future work

- The UI is browser-backed app mode, not a compiled native Windows GUI.
- Chat streaming is implemented in source, pending a live owner verification. Generation cancellation and chat export remain future work.
- Chat history uses the Edge/Chrome local browser profile and is not portable between browsers.
- No agent loop, task planner, project manager, or active project file/shell tools are connected.
- A Hugging Face model downloader runs in the browser (`static/app.js` `dlSearch`/`dlSelectModel`/`dlStartDownload`, backend `gui.py` `/api/hub-*`). Search returns results; the detail card populates on click is a **known future problem** (see below). No Python installer is provided.
- GGUF profiles are read at app startup/model discovery and cached by canonical path, file size, modification time, and parser version. The selected profile shows architecture/context/tensor summaries and metadata keys/types; complete raw GGUF value coverage remains future work.
- The option catalog parses the configured binary but still needs relevance curation and a unified editor for core/app-managed and optional flags. Typed optional overrides are editable, validated, persisted, and included in a safe argv preview. Per-model recommendations cached against hardware and runtime identity, dependency rules, and goal-driven profile adjustment remain future work.
- The report is estimate-only: it does not apply settings or validate fit with a real model load. Its built-in metadata parser records selected fields and a key/type/count index, not every raw value; it is not verified against upstream `gguf-py` yet. Budget auto-adjust, dependency/applicability reasons, progress reporting for repeated fit probes, and apply rollback remain incomplete.
- The speed/memory goal has no performance ranking until comparable prompt-processing and generation-rate measurements are collected.
- Broad integration/UI tests and clean-machine packaging are not implemented; 20 standard-library tests cover chat behavior, metadata/catalog parsers, validation, report composition, and mocked GUI endpoints.
- **Model downloader detail card does not populate on click (known, deferred).** `dlSearch` renders result buttons with `b.onclick=()=>dlSelectModel(data.results, data.results.indexOf(m))`, but `dlSelectModel(data, index)` reads `const m = data[index]`. Search returns `{results:[...]}` and results render fine; clicking a result shows "Select a model." because the click handler and function signature disagree on argument order. Fix: pass `(data.results, index)` to `dlSelectModel` (or make `dlSelectModel` read the array from `dlState.models`). Details are in the session history for this task.

See [the roadmap](docs/ROADMAP.md) for proposed phases. Old ideas and disconnected source are preserved in the documented archives; they are not part of today's active runtime.

## Local machine context

The current machine has an NVIDIA RTX 3060 (12 GB VRAM). Runtime assets, portable Python, models, setup settings, and logs are local and excluded from Git. The owned server starts automatically after app launch. Running another model at the same time may require reducing GPU layers/context or stopping the other app's model.
