# Contributing and agent handoff

This repository is intended to be understandable by its owner and by coding agents that may have no chat history. Read this file, then follow [`AGENTS.md`](AGENTS.md) for project guidance.

## Before changing code

1. Read [`README.md`](README.md), [`PROJECT_STATUS.md`](PROJECT_STATUS.md), and the current task record in [`docs/tasks/`](docs/tasks/README.md).
2. Read [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for runtime or UI changes.
3. Read [`docs/ROADMAP.md`](docs/ROADMAP.md) and [`docs/DECISIONS.md`](docs/DECISIONS.md) for product goals and boundaries.
4. Inspect `git status` and the current code before editing. Preserve unrelated changes already in the working tree.
5. If a requirement has more than one reasonable interpretation, ask the owner before committing to one. Record the answer in the relevant decision/task docs.

## Small goals and commits

- Work from one reviewable goal at a time. Write or update a task record before implementation.
- Split broad goals into ordered, independently reviewable steps. Update each step as work starts and finishes.
- Keep each commit focused on one coherent, documented milestone. Commit after its relevant checks pass; keep a failing or owner-verification-pending state explicit.
- Run checks appropriate to the changed behavior. Record exact commands and outcomes in the task record. Do not describe syntax checks as integration tests.
- For model/GPU behavior, distinguish checks that do not load a model from live inference checks. Do not start inference unless the owner authorized it for that task.
- Update `PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`, `docs/CHANGELOG.md`, and interface/help docs when their claims change.
- At handoff, leave `git status`, current task status, completed steps, verification evidence, known issues, and the next action clear.

## Recovery after a bad or interrupted attempt

1. Read `git status`, the last commit, and the active task record before editing.
2. Compare the working tree with the task's last recorded completed step. Preserve useful uncommitted work; do not bulk-reset.
3. Re-run the recorded checks before trusting a prior completion claim.
4. Use a Git rollback only after identifying the exact goal/commit to undo. Prefer a new corrective commit when preserving history is useful; use `git revert <commit>` for a committed goal. Reserve destructive reset for an explicitly identified local change that is safe to discard.
5. Record recovery actions and update the task's status so the next agent has a reliable account.

## Handoff format

Every task should leave these answers in its record:

- What did the owner ask for?
- What behavior is implemented now?
- What did not get implemented?
- Which files and interfaces changed?
- What exact checks were run, and what were their results?
- What still requires the owner or a live machine check?
- Which commit contains the work?
- What is the next recommended goal?

## Public-repository quality

Write docs as if the repository will be read from a public GitHub page without conversation context. Explain purpose, prerequisites, launch/use, configuration, commands, expected output, failure recovery, and current limitations. Link related docs with repository-relative links. Clearly label proposals, partial implementations, and verified behavior.

## Feature parity requirement

Every user-facing capability should have one underlying operation/model and be reachable from both the command-line interface and the GUI when the capability is meaningful in both contexts. See [`docs/CLI_GUI_PARITY.md`](docs/CLI_GUI_PARITY.md). The current app does not yet have a project CLI; this is a future product requirement, not an existing feature.
