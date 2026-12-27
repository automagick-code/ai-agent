# 8. The planner: goals, cards, steps, healing
State 12-25, 21:20: in every chat. ONE SWITCH (12-25 22:52): "Testing / Live" under the message box = "Test run" on the Tools page. Testing works in trials/work, live in AI-Projects; the planner and all the rest are the same (Tools, Settings, Plans can still limit the planner to test runs). A plain wish for a timer or reminder gets no plan. NEWEST, it replaces what differs below:
- A NEW PLAN is numbered plain text by the model, read by plain code (`core/plan_text.py`); the app sees each step's kind. The form with blanks (`plan_cards.make`) is only in tests.
- SMALL STEPS the app puts in, seen by him, each reported as done by the model (his word 20:25: visible, a little time lost does not matter): `core/plan_parts.py`. Install: is it here, get it, read its help. Many files: a way back, one first, time it when it is long, all, count. Program: make it, run it. Workflow: by hand, write it down, follow it on another case. An install on the way gets them too. A step that only asks ("is it here?") counts "no" as its answer.
- ARCHITECT (12-26, `core/outside_plan.py`), only when he switched it on (7): for a wish that gets a plan, an outside model is asked first how it would do it. It gets his message, nothing of his files. The LOCAL planner then makes the plan itself, with that advice beside his words. No answer or his no: the plan is made as always. Tried with a pretend service and a pretend planner only.
- FEWER STEPS (12-26, `core/plan_fold.py`, `plan_parts.py`). In 52 recorded jobs 135 of 345 closed steps were small steps of the app, and more than half of the steps done already when they opened were such ones. Now: (1) each set of small steps comes once in a job; when its turn comes again one line stands in the step instead (many files: a way back first, one, then all, count). (2) No set for a report, a count or a text. A README is writing, also when it says how to install. (3) In a new plan "run the tests", "check", "a last look" and "is Python there" go into DONE WHEN of the step before them (Python: the next program). It stays a step when nothing was made before it, when it holds work of its own, and when a plan would have less than two steps. (4) A try or test HE asked for in his own words stays a step with his words beside it, and the app puts no "run it" before it. The planner is told the same.
  The 50 recorded plans once more, without a model: 255 steps of the planner became 226, and with the small steps of the app 366 became 300; 23 plans got shorter, none longer. Whether the model works as well with fewer steps is not measured yet.
- GATES (`core/gates.py`): what is here is not installed again; no own program without a look for a finished one; what was mended goes into the workflow at once.
- GREEN / RED: the TEXT of a step is green when it will go, red when it will not (12-26; no light of its own any more, `static/js/plan_go.js`). Red = nothing is done there before he says something (a question of his is no go); also red: what stands under a red step, and what is left when the work has ended. A green step behind a red one stays green, its hover text says that the red one comes first. The mouse over a step says why in words, its card too. ONE CLICK on the sign at its left (○ or ‖) switches a step that has not begun; a click on the text opens the card, which can switch it too ("Stop before it", "Let it go"). Finished steps and goals have no color. Settings: begin at once or wait after planning; steps added later run or wait.
- SIGNS at the left, they say where the work is (a switch only for steps that have not begun): ▶ here now, ‖ it stops here, ● begun, ○ waiting, ✓ done, ✕ not done, – not needed. ◷ at the right = it waits until something is so.
- FOLDING: what stands under a step is open, also when it is finished, until he folds it with ▾; that is kept for each chat in the browser (`plan_folds.js`). By themselves only the outermost steps fold: "5 finished", "4 more".
- STOP HERE UNTIL (12-25 22:00, `core/waits.py`): a red step can wait for a step or job of any chat, a file, a command that works, or a time. The app looks once a minute without the model; then the step turns green and the chat goes on by itself (the open page sends "go on", without a page the app does it). The model can set it too (tool timer, op wait). A step that was NOT done is told once.
- SKIP TO HERE and MOVING: steps are dragged above, below or onto another one (or moved with buttons), also the one it is at. The small steps of the app stay.
- TURNS (`core/turns.py`): chats wait in line for the model; one that waits for Allow or at a red step lets the next one work.
- LEARN A PROGRAM (`core/learn_program.py`): "learn X" lays out six steps from `_workflows/Learn a program.md` (his to change): where is it, its help, the maker's pages, tries, the manual `_manuals/x.md`, follow it once. Every new chat is told which manuals exist, the tool card points to it, and what the command desk mends later is added at its end.
- PROJECT: the planner names one when the job is worth it, the app asks him; "new project called X" makes it without asking. WORKFLOWS stand in the project's `workflows/`; after one was made and followed he is offered "keep it" = for all projects (`_workflows` in the work folder). The planner is told which exist. A timer can run one.
- Two real jobs in the app went through with it (recipes, renaming files), pretend jobs mp3 and take-apart 6 of 6.
Older state, 14:00: works on paper with the real model, tested with made-up situations and stories.
His idea of 2026-12-25 10:15: project, road map, workflows, kinds of jobs and healing become ONE thing. "It's just a case of giving the model the guidance at the correct time." The project around it: 9.

## A plan is not a roadmap (built 12-26, the roadmap itself: 9)
| | Roadmap | Plan |
|---|---|---|
| What | Big things you want one day, a rough sketch | How ONE of them gets done, step by step |
| Belongs to | The project, all its chats see it | One chat |
| Written by | You, in your own words | The planner |
| Work | None. It only waits | Begins at once, or at your go |
| Ends | When you say an item is done | When its steps are through |

"Let's build a roadmap" starts the first, "make a plan" the second. "Let's do the login one" turns one item into an ordinary plan, made from your words about it and the notes since. When that plan is through, the app asks whether the item is done.

## Four levels, one tree
| Level | Example | Who makes it |
|---|---|---|
| Project | Taking programs apart | he |
| Goal | "Everything is installed" | the planner, or he |
| Card = a job of a known kind | Research, with its blanks filled in | the planner, or he |
| Steps | read three pages, write notes | the worker, under the card (3) |

## Cards (`core/plan_cards.py`)
look (understand something here), research (the web), choose, get_ready, coding, write, run (do it with many things), workflow (find a way once), use (use a workflow on one more thing), timer. Each has blanks, "complete when", and fixed advice that the app adds when the step is open.
- choose has "who": he picks (the app waits for him, always) or the model does.
- His yes before installing, buying, sending or deleting is asked by the app. It is no card.
- The planner asks him nothing. What a card can find out, a card finds out; what only he can say is a card choose where it is needed.

## A new plan
The model first lists what he asked for and what kind of thing each gives (an answer, a text, something made, something done), then the goals, each with the numbers it covers. The app checks two things by counting: everything asked has a goal, and not only cards that find out. If not, the plan goes back once with the exact words of what is missing.
A part nobody can know yet is a goal with "later" and gets its steps when its turn comes.

## A plan that is under way (`core/plan_change.py`)
The planner sees the plan (what is done far back only as one line; what comes later only as titles) and WHAT HAPPENED. It answers with changes by number, never with the whole plan: add before, add after, instead, again, drop, new goal, fill. The app puts them in.
- What is done is never thrown away. A wrong number loses nothing: it goes to the nearest place.
- NOTES FOR LATER STEPS: facts a later step needs are pinned to that step. Without this it noticed "save files of version 2 are encrypted" at step 27 and forgot it before step 31.
- Workflows that exist are listed with their steps, so that they are used and not planned again.
- When every step is done the planner looks once more through everything he asked for, also what he said on the way.

## Healing, three sizes
1. The command was wrong: the command desk mends it (4).
2. The step does not work: the planner gets the real error text and what was tried: something first, another way, pieces, the choice it stands on once more, or ask him.
3. The plan or the workflow is wrong: the later steps change, or the workflow learns it for the next time.
The app gives a thing up after four tries, also when each try has another name (a story went in circles from 3.4 to 3.9 because each new card began at zero). Then only a choice for him is possible, or going on without it. His FIX IT idea: a "fix it" is a step of its own that looks for the cause; what helped is kept.

## The planner in the place-keeper (`core/plan_walk.py`)
Plan and steps are one tree, the app walks it. The planner is asked at five moments only: a card is finished; a card does not work after the worker's own tries; he says something; a goal that was left open has its turn; everything is done. Without an answer the work goes on as planned. Goals are closed by the app. A sixth: a coding or doing step begins ("is this one sitting's work?"), which cuts giants.

Fewer questions (12-27, why: 10): results of calm steps (coding, writing, other, no news in the result) are told three at a time; the size is asked until two steps fitted, afterwards only for "whole, all, rebuild ..."; the last step and the look over everything are one question; up to 40 new steps in one change (8 before).

## How it is tested: on paper, no tool runs (his idea, 12-25 12:33 and 12:38)
| Test | What | Inbox |
|---|---|---|
| Requests | 22 requests as he writes them | part "plan", only names of `tasks/plan_try.py` |
| Situations | 18 half-done plans and one piece of news, about 13 s each | only ["cases"], `tasks/plan_cases.py` |
| Stories | a whole job: the same model plays the PC and knows a hidden truth the planner does not know | only ["story_apart"] or ["story_game"], `tasks/plan_story.py` |
| Pretend programs | real files, made-up programs that fail on purpose, the real place-keeper | part "stack", only ["fake_mp3", "fake_apart", "fake_labels"], use {"plan": true} |
All with use {"think": 512}.

## Measured 12-25
- Thinking limit: 512 is as good as 1024 and twice as fast; without a limit it goes round in circles for 80 s; without thinking the plans are poor.
- The form of the answer must stand in the prompt. Before that the thinking was right and the answer half empty: situations: first 10 of 13 right; with notes for later steps 31 of 35; after the rules for questions and big goals 9 of 12 of the hard ones (still now and then: a big part put into one card, a workflow split into several).
- First story: 30 steps, 10 of them failed, all healed, everything ended. It found by itself: Java 25 missing, the old Java still in front, where the new one is, a .NET program needs another tool, a packed one must be unpacked first. Weak: it planned the same steps for each program again instead of using its workflow, and the last common report was lost by a wrong number. Both mended after it.
- Second story after that: 19 steps, 2 failed, both healed, the workflow learned about big programs by itself, the last report was there.
- The planner in the real place-keeper on pretend programs: take a program apart 6 of 6 (7 minutes; it found Ghidra on the web, asked him, got Java, wrote HOWTO.md), three things of which one can not be done 4 of 4, mp3 4 of 6 (it noticed that the test's songs held no sound; the songs are real now).

## What earlier tries taught
- Picking from a short list goes well when the choices do not overlap; keywords alone choose wrong half the time.
- Plan once, change only when something shows it is wrong. It once planned anew after every step and did the same research 9 times.
- Tests made up by the model were believed; a wrong check is worse than none.
- Locking every step made the model worse (10 of 15 against 14 of 15 alone). Between the steps strict, inside a step free.
- A page with 30 pieces was chaotic for him: few cards, plain sentences.

## Decided by him 12-25 11:43
- After a step it goes on by itself; each step can be switched: green = go, red = wait.
- A card can be filled in on a form or by talking; both make the same card. A workflow can be put in a timer.
- What helped in healing is kept for this project first; for the card itself when it helped in a second project. He sees it and can take it back.
- Planning starts by his words ("plan", "research") or by hand in the page. Several projects can be active at once. Plans and workflows stand in the project's folder.
- The way: let it plan, READ WHAT IT THOUGHT, look at the steps, then let it follow them, then healing. The big Ghidra job comes after that.

## Next
1. He uses it in test runs and says what is wrong. 2. "In every chat". 3. Ghidra for real, on one small program. 4. A card filled in on a form. 5. What healed is kept for other projects.
STOP RULE: the Ghidra practice, `school` and `till`, with and without a plan. No better: out again.
