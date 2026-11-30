# Incremental work and agent handoff workflow

This project is developed in small goals so work can be reviewed, tested, documented, committed, and rolled back independently. This workflow is part of the product's reliability strategy: another agent should be able to resume from the repository alone after a failed or confused implementation attempt.

## Start every goal

1. Read `CONTRIBUTING.md`, `AGENTS.md`, `README.md`, `PROJECT_STATUS.md`, the applicable architecture/decision docs, and the task record if one exists.
2. Inspect `git status --short`, recent commits, and relevant source files. Do not reset, clean, or overwrite changes just because their origin is unclear.
3. Create a task record from [`tasks/TEMPLATE.md`](tasks/TEMPLATE.md) in `docs/tasks/`. Use a short stable date/slug filename. Include the user goal, scope, prerequisites, planned steps, affected files, checks, risks, and current status.
4. If requirements or product choices are ambiguous, record the options and ask the owner before making the decision. Continue only with independent work that does not depend on that answer.
5. Keep the goal small enough that one commit can describe its complete, reviewable result. If it cannot, split it into ordered goals and record the dependency.

## During implementation

- Update the task record before starting a step and immediately after completing it. Use `TODO`, `IN PROGRESS`, `BLOCKED ON OWNER`, `DONE`, or `NOT DONE` explicitly.
- Keep the record factual: what changed, why, files touched, exact commands run, output/result, and unresolved behavior.
- When discovering a mistake, document the failing assumption and verified correction where future agents will find it: tool/skill docs for invocation rules, architecture docs for system behavior, decisions for rationale, and task record for the incident.
- Build one coherent path end to end before expanding variants. Prefer shared services and schemas over a GUI implementation and a separate CLI implementation of the same logic.
- Do not mark code complete based only on source inspection when runtime behavior matters.

## Verify and finish a goal

1. Run the narrowest useful checks for each changed layer (unit/contract checks, CLI checks, GUI checks, then integration checks as applicable). Do not add or run expensive GPU/model inference unless authorized for the goal.
2. Verify documentation links and examples when docs or commands change.
3. Review the complete diff and staged files. Confirm no local models, Python runtime, llama.cpp binaries, machine settings, logs, credentials, or user notes are staged.
4. Update current status and changelog if the shipped behavior changed. Mark the task record `DONE` only for work actually completed; state any owner-run verification still needed.
5. Create a local Git commit for this goal. Use a message naming the behavior, not an internal coding activity. If checks fail, do not claim success; either fix the issue or leave the task explicitly incomplete with evidence.
6. Report the commit hash, files/docs changed, checks and results, unverified items, and the next smallest goal.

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
