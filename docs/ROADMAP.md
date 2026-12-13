# Roadmap. Goals: GOALS.md. Spec: memorymanagement.txt. Tick only after the user confirms it works.
Earlier work (A-I, M2-M13: chats, run log, tools, help request, task list, memory screen) is built.
It was a checklist, not the spec; the steps below replace old M14-M16.

## NOW: the memory system (all on agent_memory)
- [ ] S1 Stop the mess: old "current plan" removed; task results no longer saved as memories (old ones
  archived); keeps going until done, stopped by the user, or truly stuck; no self-close while idle.
- [ ] S2 Prompt builder (spec 8, 9): Advanced switch; a fresh small prompt for every step: goal, task
  tree, current and next step, failures, searched memories, last 5 exchanges, newest tool results.
- [ ] S3 (built, to confirm; d by local model in LONG-1) Real memory (spec 6, 7): a) categories and scopes set when saving: preference always, tool fact
  with its tool, project fact in its project; b) replace outdated facts, keep them marked old;
  c) at the end of each task or turn the model picks what to keep (lesson, decision, fact), the rest
  is archived; d) search tasks, events and memories with FTS5; e) Memory screen shows category, scope,
  source; edit, archive, restore.
- [ ] S4 (a-c built, to confirm; d: reader in LONG-1, screen later) Task tree and breadcrumbs (spec 5): a) subtasks to any depth with the path shown in every prompt;
  b) side tasks (a bug) return to the parent; c) pause, switch, list and resume old goals, also after a
  restart; d) load a roadmap file, keep it updated, show the whole tree on screen.
- [ ] S5 Tools and protection (spec 11-13): a) each tool's limits and shell rules sent before use;
  b) learn from a failed call and keep the working form; every change is versioned and can be rolled
  back; c) important files and folders: marked (by it or by you), tied to the project, delete refused
  with the reason; d) tool on/off and history screen.
- [ ] S6 Getting unstuck: blocked state; try a fix, search the web for the error, write down what was
  tried, put files back if it did not help; then ask for help with a filled prompt, or follow a given
  workflow. Exact steps: decide with the user first.
- [ ] S7 Acceptance: the spec 18 scenario, restarted halfway; then "research X, plan it, build it".

## NEXT: autonomy
- [ ] Help requests sent to a stronger model (API key, set in the app) and the answer fed back.
- [ ] The agent writes its own next prompt to the planner.
- [ ] Model roles (planner, coder, memory, reviewer), autonomy levels, pause (spec 3.3, 4).
- [ ] Cleanup page: preview, backup, delete only when you say (spec, retention section).

## LATER (still wanted)
Better settings configuration writer (CONFIGURATOR.md); speed benchmark/tuner; full Model Hub page;
project nicknames and file index; security reviewer; MCP; git; tool loader; browser-login sign-in;
download and set up a model from Unsloth's notes; policy rules for tools.
