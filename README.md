# Local AI Agent

This is a standalone local model application, separate from Hermes. Hermes may be used to develop the project, but the app does not call Hermes or depend on Hermes being open. The app starts and manages its own project-local llama.cpp server.

## Run it

Double-click `run.bat`. It starts the bundled portable Python without a console and opens the app in an Edge/Chrome app-mode window, with Windows' normal window controls. On first run, the chat shell opens before the setup wizard appears inside that same window. The wizard asks for a model folder and GGUF, the server executable, context size, CUDA layers, and response token limit. Completing setup starts the model. Later launches start the configured model automatically.

Use the left sidebar to start and revisit chats. Chat history is stored in the current browser profile. A compact model picker and sparkle effort button are at the bottom of the chat. Click the sparkle to choose Off, Low, Medium, or High effort. The selected effort is also available in its tooltip. Effort budgets are Off (0), Low (256), Medium (1,024), and High (2,048) reasoning tokens, leaving the configured response budget for a final answer. Model changes restart the app-owned server. Click the gateway address/status to check health and toggle details showing the connected port, process ID, executable, and recent log. Settings stays in the main window. Model loading and hardware-capacity controls are part of **Model & server**; full llama.cpp option coverage and goal-based profile adjustment are still in progress. Appearance and General are prepared for future options. The setup wizard has **Close setup**. Close the app window to stop its server, or use the menu's **Quit and stop model** command.

The read-only capacity estimator can also be called from the command line without starting model inference: `python3152\python.exe main.py --report-resources --format json`; add `--goal fit_headroom`, `--goal speed_memory`, or `--goal maximum_safe_context` and optionally `--reserve-percent 10`/`20`. Fit estimates are low-confidence until actual model loads have been measured; the speed/memory goal does not invent a speed ranking. In the app, its controls are embedded in **Model & server**. This estimator is a foundation, not yet the full automatic configuration experience described in the model/runtime plan.

## Current behavior and scope

The default model is `Qwen3.5-9B-Q4_K_M.gguf` in `Models`. GGUF header metadata is read when model files are first discovered and cached in ignored per-machine settings; the selected model's architecture, context ceiling, and tensor summary appear in **Model & server**. The same page shows a curated list of configuration-relevant settings from the configured llama-server executable, organized by category with search, help, defaults, supported choices/ranges, environment-variable names, and restart notes. Typed draft controls can override supported options; values are validated against that executable, saved with the profile, and shown in a command preview before save/restart. Budget-based auto-adjustment and explicit model/backend dependency rules are next. The server binds to `127.0.0.1`, uses the project-local CUDA runtime, and writes output to `logs/llama-server.log`. Chat streams model-emitted reasoning and final text as separate visible sections. The app does not yet plan tasks, operate on project files, or manage projects.

Qwen3.5 can generate reasoning tokens before a final answer. The **Effort** selector gives you control over that work and the interface shows reasoning as it arrives. Details and source links are in [Project status](PROJECT_STATUS.md).

## Project documentation

- [Contributing and agent handoff](CONTRIBUTING.md): public-repository contributor entry point.
- [Maintainer instructions](AGENTS.md): onboarding and rules for future coding agents.
- [Incremental workflow](CONTRIBUTING.md): small goals, step records, verification, commits, and rollback recovery.
- [CLI/GUI parity requirement](docs/CLI_GUI_PARITY.md): future mapping for commands, controls, saved state, and searchable help.
- [Task records](docs/tasks/README.md): current work, templates, verification, and handoff status.
- [Architecture](docs/ARCHITECTURE.md): launch, UI, API, server process, and argument mapping.
- [Roadmap and principles](docs/ROADMAP.md): phased plan, north star, product principles, and open decisions.
- [Project status](PROJECT_STATUS.md): implemented, partial, and unimplemented work.
- [Roadmap](docs/ROADMAP.md): proposed next phases and completion gaps.
- [Decisions](docs/DECISIONS.md): design choices and rationale.
- [Development guide](docs/DEVELOPMENT_GUIDE.md): run, configure, maintain, and diagnose.
- [File audit](docs/FILE_AUDIT.md): active files, local-only assets, and archives.
- [Changelog](docs/CHANGELOG.md): dated summary of significant changes.

## Local assets and Git

Portable Python, GGUF weights, llama.cpp binary runtime, machine-specific settings, logs, and local owner notes stay beside the app and are excluded from Git. Git tracks the source, defaults, scripts, notices, and documentation. One working folder currently serves development and run use; see the development guide for why a second copy is not useful yet.

The llama.cpp CUDA runtime can be restored with `install_llama_runtime.ps1`. That script does not install Python or fetch model weights. See [Runtime source and hashes](runtime/llama.cpp/RUNTIME_SOURCE.md) and [Local model folder](Models/README.md).
