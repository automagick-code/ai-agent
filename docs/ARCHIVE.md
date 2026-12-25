# Archive: old ideas and old files, and the way back
The ONE place for everything that is no longer used. Part 1: ideas and systems that were taken out. Part 2: where the old files are.
Looking for something? Search this file for the word first. Nothing in the archive is read by the app.

## How to get old code back
Everything that was ever in the app stands in git. The mark `before-cleanup` (commit c9c33b6, 2026-12-24) is the last state with all the old systems.
- Which files were there: `git ls-tree -r --name-only before-cleanup ai-base/core`
- One file: `git show before-cleanup:ai-base/core/recall.py`
- A whole folder next to the app: `git archive before-cleanup ai-base/core/lang -o lang.zip`
About 66,500 lines went that day. Do not put an old system back in whole; take the one part that is needed.

## Part 1. Ideas and systems
| Name | Dates | What it was | Why it went | Worth keeping | Where (before-cleanup, in ai-base) |
|---|---|---|---|---|---|
| Memory system | 12-13 to 12-24 | The model saved facts, lessons and wishes with a reach (task, project, always); checks before each save; clean up, ageing | Hardly used; needed more and more checks; one old tip steered it wrong | Never save without a source, never "tool X does not work" without the failed call; old things carry a date | core/recall, memo, items, keeping, grounded, closing, ageing |
| Search by meaning | 12-16 | Small model (bge-small, still in Models) finds notes that mean the same in other words | Went with the memory system | Words and meaning together, a rare word that differs blocks a match | core/meaning; docs/MEANING_SEARCH.md |
| Rails, work plan | 12-17 to 12-20 | The model wrote a plan and had to give a goal and a proof for every call | Paperwork, refusals and loops | Show an old answer again by its number (now `look_again`) | core/workplan/manager, board, proof |
| Driver | 12-19 to 12-24 | The app walked fixed flows (fix, feature) and gave one step with few tools | Everything outside the flows fell through | Line "what the app does after this step" | core/workplan/driver, flows |
| Jobs | 12-20 | 12 to 14 flow charts: fix, feature, change, answer, investigate, create, convert, operate, analyze, research, advise, message, app | Wrong one chosen by keywords, holes for each new case | The list of what people ask for, limits on every loop, "every path ends in a known state" | core/workplan/jobs, moves |
| Recipes (saved requests) | 12-20 | "save that as a recipe called X", "run X" | Nobody used it | Comes back as working plans (8) | core/workplan/recipes |
| Pieces | 12-21 | About 30 cards the model stuck together, later 12; a page to lay them by hand | The page was chaotic for him; many overlapped | Ways in order, with a check and known repairs, on one card | core/pieces |
| Step sets | 12-22 | Six sets: find out, plan, get ready, make, run, keep watch | Replaced by the next idea | The best description of kinds of work, with 24 real jobs (see 8) | core/pieces/sets |
| Fill-in sentences | 12-22 | The model filled blanks in six sentences, the app did the small steps | Planned too often, asked too often | Ask for a yes from the words AND the choice; only exactly what was named | core/pieces/madlib, walk, review |
| Unbreakable loops | 12-22 | Tables with every way out; the model only answered small questions | It could no longer choose what to read | A table that is refused when a way out is missing | core/loops |
| Workflow language | 12-23 | 2 pieces and a clock on 5 inner loops; "Your design" | Coding 10 of 15 against 14 of 15 for the model alone | The lists of ways things fail, for tools, choosing, searching | core/lang |
| Trail | 12-24 | The app kept a trail, a second question judged what is done | A judge that is wrong now and then is worse than none | Became the place-keeper (3) | core/trail |
| Deep research | 12-21 | Question tree, claims with checked quotes, report. 187 claims on Aider in 11 minutes | Tied to the old way | Comes back as a working plan (6) | core/deepweb |
| Tool maker, "get to know the X tools" | 12-21 | A job that made or learned a tool and tried it | Tied to pieces | Try each command with a safe example, note what must come before and after | core/maker, knowhow |
| Projects with a road map | 12-21 | "start a project", "next step", "where are we" | Tied to the old way | See 9 | core/roadmap |
| Result cards | 12-20 | What a job found was kept and shown to later jobs | Two rows after a week | See 9 | core/results |
| Project commands | 12-19 | Test and reset commands by name for a project | The command desk builds them itself | | core/projcmds |

Other ideas, never built, in case they are wanted
- Let the model run free for the first two commands; only what needs more gets steps.
- A page that shows ONE run whole: the question, what the model saw, what it answered, what the app did, where it went wrong.
- When the model says twice that a check is wrong, the app doubts the check.
- A feature that reads another program's output first gets a real sample of that output.
- A constant that is defined and never used in new code: a sign that something asked for was not built.
- Code notes tied to a file and a function, marked "look again" when it changes. A comparison with Aider before claiming "as good as".
- Different models for planning, working and checking; the planner may be a big one outside.
- Several users of the app's time: levels of freedom with one click (locked, careful, free).

His own design of the inner pieces (12-23, was built as "Your design", taken out with the workflow language). The parts worth keeping:
- FIX IT: does the app see by itself what is wrong, it mends it. Else the model is told: what we want, what we did, at which step, what does not work, and from the second try on what was tried already; its answer goes back to the BEGINNING of the step that failed. Tries 4 to 6: a web search first. After 6: ask him. Never the same repair twice; a repair that did not help is undone before the next; no repair inside a repair; a password or his "no" goes straight to him.
- FIND OUT: one question, where to look, answer with proof, or "what is the next question?". Up to five matches: look at all.
- DECIDE by logic: money, sending, danger: ask him. Small risk that can be undone: go on.
- OUTPUT: to a file, to the chat, a question to him, or a prompt for another model.
- A cron job is a timer on a workflow. Running a saved workflow for another case: check that the blanks were really changed ("run it for Schmidt" did Miller again).

What was measured then about planning with this model
- Choosing with thinking (limit 1,200 tokens, about 23 seconds): 70 of 73 in long talks, twice; without thinking 57 of 73. An answer shape that forbids an empty plan helped, a label "answer or work" did harm.
- The dangerous mistakes are in the words of a step, not in the kind of step: "get rid of the temp stuff" became Temp, Downloads and old Windows. So read the WHAT. The app itself holds every install, delete, payment and sending.
- Plan once and walk along it. After each step one short question "does the plan still fit?". The same step at most twice, then ask him.
- Checks made up BEFORE the work were wrong and sent simple jobs astray.
- The model counts badly: the app counts.

How other agents do it (read in their source 12-16 and 12-17: Hermes, Codex, claude-mem, Letta, Qwen Code, Mem0, Engram, Graphiti, Goose, OpenHands, smolagents). They agree: the start of the prompt stays fixed; only a little is always sent, the rest is looked up; saving happens after the work; "nothing to save" is normal; raw chats are kept. Plain code is a better judge of "done" than a model.

## Part 2. Old files on the PC: `archive/` (not in git)
`archive/INDEX.md` lists every pack: what it is, where it stood, when it can be thrown away. In short:
| Folder | What |
|---|---|
| old-docs | The first design papers, the long memory specification, search by meaning |
| old-code | Trial copies and packs of 12-12 to 12-24 |
| old-data | Earlier settings (`settings/`, the way back), the old memory store, what the old systems had saved, old prompts |
| replaced | The files of the app before each change, by time |
| test-runs | Old test runs with the real model, packed |

## Part 3. The old papers of the Claude project
Up to 12-25 the project held 43 papers. What was right in them stands in this spec; the ideas stand in part 1.
| Old paper | Now in |
|---|---|
| GOALS, WORKFLOW-RULES, DESIGN, memorymanagement.txt | 1-GOALS, 10-TESTING |
| DESIGN-STACK, DESIGN-TRAIL | 3-STEPS, 7-MODELS (how the server behaves) |
| TOOLS, DESIGN-EXTEND | 4-TOOLS, 8 |
| DESIGN-COMPUTER | 5-COMPUTER |
| RESEARCH, RESEARCH-MEMORY, MEMORY | this file, 9-PROJECTS |
| SPEC-SPEED, CONFIGURATOR | 7-MODELS |
| DESIGN-JOBS, -PIECES, -SETS, -MADLIB, -LOOPS, -LANGUAGE, -DRIVER, -WORKPLAN, BUILD-LANGUAGE, STATUS-WORKFLOW | 8-WORKING-PLANS, this file |
| DESIGN-PROJECTS | 9-PROJECTS |
| PLAN-C1 | 4-TOOLS (code help) |
| ROADMAP, PLAN-intake, WHERE-WE-ARE | 1-GOALS, HANDOFF |
| TEST-ROUNDS, RUN4, NIGHT-PLAN, NIGHT-LOG, HANDOFF-NOW, HANDOFF-FREE-RUN | diaries; their lessons stand in LESSONS and 10-TESTING |
| docs/START, HELP, ROADMAP, ARCHITECT | instructions for the first app; copies in `archive/old-docs` |
| llama-help.txt, llama_flags_sorted.csv | the flags of an old llama.cpp; the app asks each version for its own list |
| GHIDRA-REFERENCE | stays as it is: the reference for taking programs apart |
