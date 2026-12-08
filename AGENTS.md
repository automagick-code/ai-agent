# Instructions for future coding agents

Read these first, in this order:

1. `CONTRIBUTING.md` for how to resume, plan, verify, document, and commit work.
2. `README.md` for user-facing purpose and launch path.
3. `PROJECT_STATUS.md` for what currently works and what does not.
4. The active record under `docs/tasks/` for work in progress, exact checks, and next action.
5. `docs/ARCHITECTURE.md` before changing process, browser, or server behavior.
6. `docs/DEVELOPMENT_GUIDE.md` before running or packaging the app.
7. `docs/DECISIONS.md`, `docs/ROADMAP.md`, `docs/CLI_GUI_PARITY.md`, and `docs/FILE_AUDIT.md` for rationale, plans, interface mapping, and archive boundaries.

Keep documentation synchronized with implementation. Update `PROJECT_STATUS.md` when a capability changes, `docs/ROADMAP.md` when plans change, and `docs/CHANGELOG.md` for notable completed work. Record partial work as partial. Do not describe a planned capability as implemented. Add enough detail that a new maintainer can continue without relying on conversation history.

## Product boundaries

- This is a standalone local Windows application, separate from Hermes. Hermes is not imported, called, or required at runtime.
- The application owns a child `llama-server.exe` process and talks to the server on loopback. It does not attach to or kill another application's server.
- The intended backend is llama.cpp with native CUDA. Do not substitute Vulkan or `llama-cpp-python` without revisiting the decision with the owner.
- Models and the portable Python distribution are project-local runtime assets. Their large/binary files are intentionally excluded from Git.
- The current app-shell milestone is a dependable foundation. The primary product success criterion is a long-horizon orchestrator that can plan, execute, resume, delegate, incorporate feedback, and verify work. Broad tool quantity is secondary until that core works.
- Keep the orchestration layer provider-neutral: local is preferred, while online planners/workers are allowed. Do not hardwire task state to one model or transcript format.
- The owner's desired eventual computer-control mode has no per-action prompts and no app-imposed sandbox. Do not silently claim to bypass Windows account permissions or UAC. A configurable restriction structure is a very long-horizon goal.
- Make progress visible through plans/summaries, action records, results, and verification. Raw model-emitted reasoning is optional when available; durable task state and evidence must not depend on it.

## Change discipline

- Preserve user data, models, Python, runtime binaries, and logs. Never delete these as cleanup.
- The `archive/legacy-agent` tree is unverified historical code. Do not wire it into the active app without reviewing each module and its file/process permissions.
- AVOID silently installing pip dependencies: the launcher's GUI is standard-library Python plus a system browser, so prefer zero-new-dependency designs. If a dependency is genuinely required (e.g. huggingface_hub for the model downloader), ASK the owner first and report what it adds — do not pick an alternate path on your own.
- Do not launch model inference as a check unless the owner requests it. Syntax checks and metadata inspection are appropriate.
- The current `tests/` suite has three no-model chat request/stream checks. Run `python3152/python.exe -m unittest discover -s tests -v` for changes to chat request budgets or stream parsing. Keep hardware/model integration checks separate and do not launch inference unless the owner requests it.
- Do not commit machine-specific setup, logs, model weights, or packaged runtime binaries.
- For each goal, keep a task record updated while working; don't wait until the end to reconstruct progress. Follow `CONTRIBUTING.md`.
- Map future tools/settings/saved state to shared services, an agent-friendly CLI, GUI controls, and linked searchable help. The general CLI does not exist yet; see `docs/CLI_GUI_PARITY.md`.

## Source of truth

The active entry points are `run.bat`, `gui.py`, and `config/config.json`. Per-computer setup is stored in ignored `config/ui_settings.json`. Older proposals moved under `docs/archive/legacy-plans`; older disconnected code moved under `archive/legacy-agent`.
