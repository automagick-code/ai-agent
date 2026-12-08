# Task: Record long-horizon agent vision and sequence

- **Status:** DONE.
- **Owner request:** Document the agent's primary goal as reliable long-horizon planning and execution, using a replaceable local-first orchestrator, optional online planning, delegated agents, persistent memory/task state, broad eventual computer control, resource-aware server management, visible progress, and selected inspiration from Hermes.
- **Roadmap link:** [`docs/ROADMAP.md`](../ROADMAP.md), Phase 5 after model/runtime profiling.
- **Branch/working tree:** `master`; the app-shell implementation is a separate uncommitted task and must remain clearly labeled as pending owner verification.
- **Related commits:** initial baseline `abb058ea9bec18c5998e05472857f4549f36bca0`; contributor workflow `b1e36e967b88c998d22388df5eaaea4c667d9de9`.

## Outcome

The project docs state one core success criterion, separate confirmed requirements from proposals, put long-horizon evaluation before broad feature expansion, and record unresolved choices for the owner instead of silently deciding them.

## Scope and boundaries

- In scope: product brief, roadmap sequence, design direction, agent-maintainer instructions.
- Out of scope: implementing orchestration, memory, tools, providers, workers, WSL, or server resource scheduling.
- Confirmed: local is preferred but provider is replaceable; online planning is allowed; broad computer control without per-action prompts or app-imposed sandbox is a long-term requirement; progress summaries/actions/results/verification satisfy visibility when raw reasoning is unavailable.
- Open: benchmark tasks, memory storage format, first online provider method, model-emitted reasoning display policy, and worker concurrency.

## Plan and progress

- [x] Step 1 — capture the owner-confirmed north star and product requirements (**DONE**).
- [x] Step 2 — sequence the roadmap around an end-to-end long-horizon task loop (**DONE**).
- [x] Step 3 — label architecture ideas and unresolved decisions as proposals/open (**DONE**).
- [x] Step 4 — run a whitespace/content review and commit the documentation goal (**DONE**).

## Implementation notes

| Date/time | Step | Change/evidence | Files/interfaces |
|---|---|---|---|
| 2026-11-26 | 1–3 | Expanded project brief, resequenced roadmap, updated design decisions and future-agent instructions. (Note: PROJECT_BRIEF.md was later merged into ROADMAP.md; WORKFLOW.md was merged into CONTRIBUTING.md.) | `docs/ROADMAP.md`, `docs/DECISIONS.md`, `AGENTS.md` |

## Verification

| Check | Exact command/action | Result | Limits |
|---|---|---|---|
| Documentation review | Compare owner-confirmed statements against brief and roadmap; inspect open-choice labels | Passed | This is a requirements record, not an implementation check. |
| Diff whitespace | `git diff --check` | Passed | No code changed in this goal. |

## Open issues and owner checks

- The specific evaluation tasks and pass thresholds need owner examples before Phase 5 implementation. Model/runtime profiling is now a prerequisite.
- Candidate memory design remains a proposal; do not implement a database choice without discussing it.

## Handoff / next goal

- Completed: project north star and roadmap sequence recorded.
- Not completed: any agent implementation; this goal is documentation only.
- Next recommended goal: owner reports any further vision details, then choose concrete evaluation tasks before planning the orchestrator implementation.
- Commit: included in the focused vision documentation commit; see `git log -1`.
