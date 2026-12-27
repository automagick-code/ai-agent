# 3. Steps: how it keeps its place
Built 12-24, in use for every chat with tools. Files: `core/stack.py` (the place), `stack_chat.py` (the real chat), `stack_check.py` (checks), `stack_also.py` (one report for several steps), `step_before.py` (what is there already), `own_words.py`, `stack_view.py` (the Plan panel).
In one line: STRICT between the steps, FREE inside one. The app owns the place; no model is ever asked whether something is done, what kind of message it is, or whether this is a side trip.

## A step
What it is, its state (waiting, open, done, not done, not needed), its result, what the user said while it was open, a log of what was done. Steps can hold steps, as deep as needed. The first message of a chat is step 0, the whole job.

## What moves the place (nothing else does)
| Who | How |
|---|---|
| The model | `step_finished` with the number of the open step and a result. A wrong number is refused |
| The model | `also` in the same report: other steps this work has done along with it, each with a few words on what was done (12-26) |
| The model | `add_steps`: smaller pieces under the open step. Small things in the same file belong together in one step |
| The model | `need_first`: one thing that has to be done before it can go on |
| The app | a check fails: a mending step opens under it, with the real error text |
| The user | a click on a step in the Plan panel |
A failed tool call moves nothing. A message of the user moves nothing.
`look_again` shows an old answer or a finished step again.

## His words
- Beside every step stands the line of HIS list it comes from, word for word, because the model rewords and loses details. On three real plans 60 of 64 steps got the right line, 4 none, none a wrong one.
- A step the PLANNER wrote has his line or sentence beside it too (12-27, `own_words.beside`; before that only steps the worker made): on 319 recorded cards 126 got one, 1 of 90 looked at was wrong. It is said that his later words count more.
- What he says while a step is open belongs to that step. When it closes, his words go up and are shown once more at the end: "is each of it done or answered?" Questions carry the answer they got.
- A question in the middle is answered and the work goes on. A plain "no, it is not done yet" does not close the job (that happened once, 12-25).

## Work done ahead (12-26)
The model works ahead of its steps and then did them a second time. Counted by hand over 51 jobs of the trials: about 44 of 341 steps, in 20 jobs, were done already when they opened (at least: only where the model said so itself). It cost about 53 calls besides the closing, of 1,782. It can not be fixed fully; two small things help:
- ONE REPORT, SEVERAL STEPS (`core/stack_also.py`). A step named in `also` is closed only when it is an open step of this job and the report says in a few words what was done for it. It stays open, and the model is told why, when it asks him something, waits or is red; when it holds a wish of his (said there, a line of his list, or a step he added) the report does not mention; when a file it had to make is not there; when it is research or a part not planned yet. A step with open pieces is closed only when all pieces are named too. The planner is asked once for all of them.
- WHAT IS THERE ALREADY (`core/step_before.py`). When a step opens, up to three files and the last test run of this job that touch it are shown, with the step and call they come from, and the hint to look there first and to close the step at once if it is done. Matched by plain words: file names in the step, words of its first sentence in file names. It is a hint, no check. In the recorded runs 142 of 310 steps would have got it, about 290 characters each.

## While he fills the roadmap (9)
He lists big things for later: no steps, no plan, no research, and tools that change, run or search the web are refused by the app (`core/roadmap_chat.py`). Its answer ends the reply, nobody pushes it to go on. "Put X on the roadmap" in the middle of a job with steps: X goes on the roadmap only, the open step and the plan do not change.

## When the window fills up
At 70% the oldest turns go until 35% is left. Then the model gets: the way from the top job to the open step, his words for these, the results of finished steps, what was done and found out at the open step, how many steps come after. Its thinking is never sent back, only what it said; the thinking is kept in the chat window and on disk.
Results take about 12% of the window, the log of the open step about 10%.

## Checks when a step closes
The app chooses by what happened, never the model: the project's tests are not worse than before; the command that failed now works; the file that was asked for is there; an installed program answers; a command he wrote down himself did not end in a crash the last time (12-27, each command once). No natural check: the model's word counts. The model sees only the real error, never "prove it".

## When the question rests on a mistake (12-26)
"One person used it at night, write the name to night.txt", and all four had. The model saw it, held his sentence for a fact and the file for a riddle with one right answer, and took broken lines for the hint. It was in no plan and no check asked for a name: it was the prompt, which said what to SAY but not what goes into the FILE. In a second run the planner also wrote DONE WHEN "one name and one number".
- What was found is the answer, and it goes into the file in place of the name (`FACTS` in `core/roles.py`). The planner (`plan_text.py`) never makes "one name" the end of a step that finds out. `found` = yes also means: looked, and it is otherwise.
- No check and no extra step. The file still has to be there; what stands in it is the model's word.
- The sentence before it was put into the prompt file again at every reading, twenty times in one afternoon. A replaced line must not stand inside its own replacement; the file mends itself at the next start.
- Tried 12-26: with that prompt the model did not write the wrong name, but counted the same thing for 18 minutes in new ways ("I can not justify ann"). So a small job without steps is told every 10 commands: when the last ones say the same, that is the answer, write it and stop (`CIRCLING` in `stack.py`).
- Thinking in circles (`core/in_circles.py`, 12-26): ten times "let me reconsider / re-read" in ONE thought and the app breaks that thought off and tells it to answer with what it found. Measured on 150 runs: at most 4 when all goes well, 43 and 50 in the bad ones. At most three times in one reply. And a small job with 8 calls and nothing written is told that the user can be wrong (`LOOKED` in `core/stack.py`).

## Stuck and too big
- The same failure three times, or "it can not be done": the choices are another way, smaller pieces, something else first, ask the user. After that "not done", go on, one more try at the end. Three steps in a row not done: stop and tell him.
- OUTSIDE HELP (12-26, `core/outside_help.py`), only when he switched it on (7): before a step is given up, when the same call kept failing, or when the model calls `ask_for_help`, a bigger model is asked: the job, where it breaks, what was tried. The answer comes as an app note or as the answer of the tool, never as his word, and every permission counts as always. What came of it goes back with the next question, at most 3 answers for a step (a setting). A no of his, no answer or the limit: the step is given up as without it.
- The chat filled up twice in one step: split it, 2 to 7 pieces.
- 40 calls in one step without a change: told once, in stronger words, to close it.
- Stopping without a call: the place is shown again; after three times it goes back to the user.

## Kinds with their own instructions
Research (see 6). The instructions belong to the highest step that has them, so a research makes one report. `core/stack_kinds.py`.

## What was tried and is not switched on
`look_back`: once, at the end, all his words again and "look at everything". One run of 40 items: 19 more calls, nothing found to mend.

## Results with the real model (Ornith 35B)
| Test | Place | Right | Time |
|---|---|---|---|
| 12 items, a deep bug in 5 | kept, through every clearing | 13 of 14 | 29 min |
| 40 items, before his own words stood beside the steps | kept | 37 of 42 | 44 min |
| 40 items, grouped by file | kept | 38 of 42 | 13 min |
| 40 items, one by one, with look_back | kept | 40 of 42 | 47 min |
| real chat: small talk, files, wishes, 5 steps | right 9 of 9 | | |

## Open
- It does not look things up by itself when it does not know how something is done. Rule agreed 12-25: research before making a tool of its own.
- "It runs without an error" is taken for "it is right".
- 17 of the edits in one run changed nothing (old and new text the same).
- STOP RULE: when the place gets lost in the runs with a lying model or in the 40-item run, the idea is dropped, not patched.
