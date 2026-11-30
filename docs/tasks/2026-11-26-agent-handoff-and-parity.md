# Task: Document incremental agent workflow and CLI/GUI parity

- **Status:** DONE.
- **Owner request:** Keep detailed public-GitHub-quality documentation so another agent can resume from the project directory. Work in many small goals, record plans and progress incrementally, test, document outcomes, and commit goals so Git rollback is useful. Give agents a command-line interface for capabilities and let the owner control the same tools/settings/saved state through the GUI with linked searchable help.
- **Roadmap link:** [`docs/ROADMAP.md`](../ROADMAP.md), cross-cutting requirement and Phases 1–5.
- **Branch/working tree:** `master`; the chat-first app-shell task is already present as uncommitted work. Keep its record separate.
- **Related commits:** initial baseline `abb058ea9bec18c5998e05472857f4549f36bca0`.

## Outcome

An agent entering without chat history can find the required reading order, create a small task, update it during each step, run and record checks, update relevant docs, inspect the diff, and make one focused local commit. Future features must map shared operations, state, help, and validation to both CLI and GUI.

## Scope and boundaries

- In scope: contributor onboarding, incremental task records, rollback/handoff guidance, explicit parity requirements, docs links.
- Out of scope: implementing a CLI, searchable GUI help, tool catalog, or settings-schema system in this documentation goal.
- Assumption: relative GitHub-style links are the source links for project documentation.
- Decision needed later: command naming/output contract and exact help/search design should be designed with the first real CLI-capable feature.

## Plan and progress

- [x] Step 1 — inspect existing handoff/workflow docs and current working-tree state (**DONE**).
- [x] Step 2 — create contributor and incremental work instructions with a task template (**DONE**).
- [x] Step 3 — document the future CLI/GUI mapping and searchable help requirement (**DONE**).
- [x] Step 4 — link the docs from repository entry points and maintainer instructions (**DONE**).
- [x] Step 5 — inspect links/status and run a whitespace diff check (**DONE**).
- [x] Step 6 — create a focused documentation commit separate from the unverified app-shell implementation (**DONE**).

## Implementation notes

| Date/time | Step | Change/evidence | Files/interfaces |
|---|---|---|---|
| 2026-11-26 | 2–4 | Added `CONTRIBUTING.md`, workflow, parity spec, task index/template, and task records. | See staged diff / files above. |

## Verification

| Check | Exact command/action | Result | Limits |
|---|---|---|---|
| Diff whitespace | `git diff --check` | Passed | No tests were needed for this docs-only goal. |
| Link/content spot check | `rg` and file review | Passed | Relative docs links reviewed; not a rendered public website check. |

## Open issues and owner checks

- The active app-shell implementation is a separate task and still awaits owner UI/model verification.
- The CLI and GUI parity material states future requirements; no general CLI exists yet.

## Handoff / next goal

- Completed: documentation source files, relative-link review, whitespace check, and focused commit.
- Not completed: focused commit.
- Next recommended small goal: review the app-shell implementation and commit it as its own goal after owner manual checks; then define the first long-horizon evaluation task.
- Commit: included in the focused commit for this goal; see `git log -1`.
