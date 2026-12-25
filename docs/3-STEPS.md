# 3. Steps: how it keeps its place
Built 12-24, in use for every chat with tools. Files: `core/stack.py` (the place), `stack_chat.py` (the real chat), `stack_check.py` (checks), `own_words.py`, `stack_view.py` (the Plan panel).
In one line: STRICT between the steps, FREE inside one. The app owns the place; no model is ever asked whether something is done, what kind of message it is, or whether this is a side trip.

## A step
What it is, its state (waiting, open, done, not done, not needed), its result, what the user said while it was open, a log of what was done. Steps can hold steps, as deep as needed. The first message of a chat is step 0, the whole job.

## What moves the place (nothing else does)
| Who | How |
|---|---|
| The model | `step_finished` with the number of the open step and a result. A wrong number is refused |
| The model | `add_steps`: smaller pieces under the open step. Small things in the same file belong together in one step |
| The model | `need_first`: one thing that has to be done before it can go on |
| The app | a check fails: a mending step opens under it, with the real error text |
| The user | a click on a step in the Plan panel |
A failed tool call moves nothing. A message of the user moves nothing.
`look_again` shows an old answer or a finished step again.

## His words
- Beside every step stands the line of HIS list it comes from, word for word, because the model rewords and loses details. On three real plans 60 of 64 steps got the right line, 4 none, none a wrong one.
- What he says while a step is open belongs to that step. When it closes, his words go up and are shown once more at the end: "is each of it done or answered?" Questions carry the answer they got.
- A question in the middle is answered and the work goes on. A plain "no, it is not done yet" does not close the job (that happened once, 12-25).

## When the window fills up
At 70% the oldest turns go until 35% is left. Then the model gets: the way from the top job to the open step, his words for these, the results of finished steps, what was done and found out at the open step, how many steps come after. Its thinking is never sent back, only what it said; the thinking is kept in the chat window and on disk.
Results take about 12% of the window, the log of the open step about 10%.

## Checks when a step closes
The app chooses by what happened, never the model: the project's tests are not worse than before; the command that failed now works; the file that was asked for is there; an installed program answers. No natural check: the model's word counts. The model sees only the real error, never "prove it".

## Stuck and too big
- The same failure three times, or "it can not be done": the choices are another way, smaller pieces, something else first, ask the user. After that "not done", go on, one more try at the end. Three steps in a row not done: stop and tell him.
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
