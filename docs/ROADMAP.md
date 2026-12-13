# ROADMAP (2026-12-13). Design: docs/DESIGN.md. One step at a time. Tick only after the user confirms.

## Rules for the builder (local model)
Run the app in **Standard** memory while building (plain full context). Read DESIGN.md, then only your step.
Write the test first (ai-base\tests). From ai-base run:
`..\python3152\python.exe -m unittest discover -s tests -t . -v`  (same with `-s tasks`)
Never use `-m unittest tests.name`: this Python does not find it. All pass: commit, push, list
"Please check:", STOP. Same thing fails twice: find the cause, then docs\HELP.md.

## Steps
- [ ] **R1 No more cutting** (core\promptbuild.py, its tests)
  Advanced = full history and tool results, plus DESIGN prompt part 4 on a copy of the newest message.
  Delete KEEP_STEPS / OLD_CHARS / TURN_CHARS cutting. core\context_budget.py still handles 70%, and
  whatever it removes is named: "[removed: read_file db.py; read it again if needed]".
  First fix agent_memory\search.py (test: tasks\test_search.py, SQL has too few bindings).
  User check: a job needing two files reads each once.
- [ ] **R2 Data items** (agent_memory\db.py, core\memo.py, core\lessons.py, core\agent_tools.py, longmode.py)
  Add the two columns. A `memory` tool: add / update #id / drop #id, fields as in DESIGN. Prompt shows
  items with IDs. `remember` becomes this tool. Standing rules added.
  User check: "read X and remember how Y works" gives a short readable item; "correct it" updates the same ID.
- [ ] **R3 Close a task** (core\longtask.py, longmode.py, lessons.py)
  Forced question at task close; apply carry-up / drop / replace. Remove the automatic command lessons
  (lessons.Tracker) and archive the old ones.
  User check: after a 4-part job, Memory shows a few readable items, no command dumps.
- [ ] **R4 Errors** (core\agent_loop.py, longtask.py)
  Second failure of a tool opens the fix subtask and sends the DESIGN fix prompt.
  User check: ask it to wait 10 seconds. It saves why `timeout /t` fails; in a new chat it is right first time.
- [ ] **R5 Small context per subtask** (promptbuild.py)
  Closing a subtask removes its raw results (notes stay). Before any cut, ask for notes.
  User check: the same job passes with context set to 16k.
- [ ] **R6 Screen** (static\js\memory.js, web\api_memory.py)
  Edit, tick, delete goals and tasks; edit item type/keep; show when last sent; list likely duplicates.

## After R6 (still wanted)
Important-file protection; roadmap file loaded and shown as a tree; pause/switch/resume polish;
restart-halfway test (spec 18); help sent to a stronger model by API; the agent writes its own prompts
and decides whether to code a feature or hand it to the planner; earlier features (old ROADMAP "LATER").
