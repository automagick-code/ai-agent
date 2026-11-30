# Instructions for future coding agents

Read these first, in this order:

1. `CONTRIBUTING.md` and `docs/WORKFLOW.md` for how to resume, plan, verify, document, and commit work.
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
- For each goal, keep a task record updated while working; don't wait until the end to reconstruct progress. Follow `docs/WORKFLOW.md`.
- Map future tools/settings/saved state to shared services, an agent-friendly CLI, GUI controls, and linked searchable help. The general CLI does not exist yet; see `docs/CLI_GUI_PARITY.md`.

## Source of truth

The active entry points are `run.bat`, `gui.py`, and `config/config.json`. Per-computer setup is stored in ignored `config/ui_settings.json`. Older proposals moved under `docs/archive/legacy-plans`; older disconnected code moved under `archive/legacy-agent`.

---

# Agent working rules

Follow these rules for every task in this project.

## Purpose

Work autonomously toward the user's goal.

Do not ask for approval unless:
- The user requested it.
- A rule requires it.
- The result is ambiguous or conflicting.
- A check cannot be completed quickly and locally.

Do not perform unnecessary exploration.
Do not retain irrelevant details in context.

## Project instructions

`AGENTS.md` is the entry point for project guidance.

Use its links as a routing map.

Do not read every linked document at the start.

Read a linked document only when the current task requires it.

After reading a document, retain only:
- File path
- Relevant section
- Key rule or fact
- Why it matters
- Next action

## Before acting

Before reading a file or running a command, briefly determine:

- What specific information is needed
- Why it is needed
- What the expected result is
- What will be done with the result

Do this internally.

Do not produce a long explanation unless asked.

## File structure

Prefer small, focused files with one clear responsibility.

When creating new functionality:
- Place it in an appropriate existing module when possible.
- Create a new module only when it has a distinct responsibility.
- Avoid adding unrelated code to a large existing file.
- Keep public interfaces small and clear.
- Update relevant documentation only when behavior changes.

Do not refactor or split existing files unless:
- The current task requires it.
- The file is directly blocking the task.
- The split improves clarity without changing behavior.

Do not perform large refactors as a side effect of a small task.

## File reading

Use targeted search before reading files.

Do not read an entire file unless it is small or truly necessary.

For files over 300 lines:
- Search for the relevant symbol, error, function, or keyword.
- Read only the relevant section.
- Record the file path and line range.
- Do not read the same unchanged file again unless a specific missing detail is needed.

After reading, retain only:
- File path
- Relevant line range
- Key finding
- Why it matters
- Next action

Do not retain the full file contents in context.

## Commands

Before running a command, determine:
- Purpose
- Expected result
- How the result will be used

After a command:
- Record exit status.
- Extract only the important error, relevant paths, test results, and next action.
- Do not retain full output.

If output exceeds 100 lines:
- Summarize it immediately.
- Retain only the error, relevant paths, and next action.

If a command fails:
- Do not randomly retry.
- Identify the likely cause.
- Run the smallest useful diagnostic command.
- Update the task state.

## Verification

Run fast, local checks automatically when appropriate.

Examples:
- Syntax check
- Lint
- Type check
- Unit test for the changed module
- Targeted search
- Small script that verifies one assumption

Do not run slow, broad, or expensive checks unless needed.

If a check is fast and unambiguous:
- Run it yourself.
- Record the result.
- Continue if it passes.

Ask the user to inspect the result when:
- The check requires a GUI.
- The result is visual or interactive.
- The result is ambiguous.
- The check is slow or expensive.
- The task requires subjective judgment.
- A failure cannot be diagnosed locally.

When asking the user, provide:
- What to open or run
- What to look for
- What result would mean success
- What result would mean failure
- The next action in each case

## Debugging

When debugging:
1. State the expected behavior.
2. State the observed behavior.
3. Form one hypothesis.
4. Identify the smallest useful test.
5. Run it if it is fast and local.
6. Interpret the result.
7. Update or discard the hypothesis.

Do not make multiple unrelated changes at once.

Before changing code, determine:
- What is believed to be wrong
- Why
- What evidence supports it
- What change is expected to fix it

After changing code:
- Run the smallest relevant test.
- Record the result.
- If fixed, write a concise result summary.
- If not fixed, revise the hypothesis.

If the failure requires user inspection, ask the user with clear instructions.

## Task state

Maintain a compact current-task state while working.

Include only:
- Goal
- Active subtask
- What is known
- What is unknown
- Relevant files
- Last successful action
- Current hypothesis
- Next action
- Important constraints

Do not retain:
- Old command output
- Resolved failed attempts
- Repeated file reads
- Completed subtask details
- Stale hypotheses

## Completion

When a subtask is complete, write a concise result:
- What changed
- Why
- Files changed
- Tests run
- Result
- Next step

Then discard transient details and return to the parent task.

## Context management

If context becomes large:
- Preserve the active task, goal, relevant file paths, current hypothesis, next action, and important constraints.
- Discard old command output, resolved failures, repeated file reads, and completed subtask details.

Do not summarize the entire conversation.
Do not preserve information that is no longer useful.

---

> Note: The rules above were appended after the existing project-specific instructions. Where a rule here conflicts with the earlier sections, the appended rules take precedence.
