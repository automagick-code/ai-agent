# 10. Testing
## Without a model
From the app's folder: `python -m unittest discover -s tests -t .` 76 files. `tests/stack_fuzz.py` plays a model that lies, forgets and repeats; more than 9,000 runs without losing the place. `test_hubview` "a page at rest costs nothing" fails now and then when the PC is busy.

## With the real model
Tools page, tab Bench, or a request file `config/bench_inbox/NNN.json`:
| Request | Does |
|---|---|
| `{"do":"restart"}` | restarts the app, needed after new code |
| `{"do":"stop"}` | stops the test that runs |
| `{"do":"keep","on":true}` | one test after the other until `false` |
| `{"do":"compose","set":"lang","part":"stack","only":["forty"],"use":{"window":100000,"minutes":40}}` | long jobs |
| `... "part":"chat","only":["own"],"use":{"say":["..."]}` | any message through the real chat |
| `... "part":"input"` | mouse and keyboard on the practice window |
| `{"do":"speed","ctx":"100000","kv":"q8_0","full":true}` | the speed test |
`use` also takes `without` (tools left out), `check` (false: no checks), `from` (go on with an old run). `status.json` in the same folder shows what runs. Results: `logs/compose/<time>/summary.md`.
Jobs: twelve (a deep bug in item 5), forty (small items, a trap in 23), trips, shop, score, till, school, dry_ghidra (a pretend program and pretend tools).

## Keep testing (12-26 16:54, his word: "do tests unless I tell you to stop")
Tools > Bench, button "Keep testing", or `{"do":"keep","on":true}` / `false` in the inbox. `web/keep_testing.py`: the app gives itself one test after the other, round and round, without Claude, without the page and without anybody at the PC: the ordinary messages of `tasks/everyday.py` (dictated style, hidden checks) mixed with the long jobs. No mouse, no window. When he writes in a chat the test is broken off, and it goes on after five quiet minutes; requests in the inbox go first. One line for each in `logs/keep_testing.md`: read that first, then the folder of what went wrong. New faults: mend, a test, ship, restart; the switch stays on over a restart.

## Jobs through the page (the way of the night 12-26)
Ordinary messages like his, one after the other, with the switch on Testing: files go to `trials/work`, chat and steps to `trials/runs`. Afterwards look at every call that failed or was refused, not only at the end of the job. What was found stands as a test in `tests/test_night_faults.py`. 24 jobs, about 10 minutes each: sorting photos, a log report, conflicting rules, a program that does not exist, a change of mind, a project over two chats, learning a program, a household money program (20 steps, 22 minutes, 21 tests, worked).

## Rules
1. Judge a run by the place first, then by what is right.
2. Read what the model thought, not only the score. Say what was asked, what broke, what was changed, was it lost, why slower.
3. One run is chance. Compare with and without on the same jobs.
4. First show the problem in a run, then build. Say beforehand what would make us stop.
5. Look at the test itself first: three Ghidra practice runs, and two were spoiled by the test tool.
6. New code only goes on the PC when no test runs. Every replaced file is in git.

## With and without the special tools (12-25, 20 minutes each, one run)
The special tools are two of the app's own: `find` (searches the project and shows the place with the lines around it) and `change_where` (finds, compares and changes many places in one request). "Without" = the model had only the plain ones: read, search, edit. The rows are practice jobs in coding; the numbers are how many of the job's hidden checks passed.
| Job | With | Without |
|---|---|---|
| shop | 14 of 14, 15 min | 13 of 14, out of time |
| score | 12 of 12, 20 min | 7 of 12, out of time |
| till | 4 of 14, out of time | 4 of 14, out of time |
| school | 2 of 12, out of time; 9 of 12 with 40 minutes | 3 of 12, stopped early |

## Ghidra practice
Three runs of 30 to 40 minutes, never past step 1. The last one was fair: it did not look on the web and wrote its own disassembler. This is the test for 4 (rule 3) and 8.
Ghidra 12.2 and 12.1.4 (`C:\Tools`) and Java 25 are on the PC, so it can be tried for real.

## Review of the night 12-26 / 12-27 (every run read, 12-27)
91 lines in the list, 85 folders. Read again: every one that was not fully right or was slow. Five early folders (shop, twelve, till, score, school up to 20:00) were not there to read. "Stopped", "parked" and BROKE while the app was being shipped are no faults; `club` lost both runs that way.
| Run | What broke | Whose fault | Lost? | Now |
|---|---|---|---|---|
| logs 1 of 13, 40 min | Ten things were done. Then the last quote of ONE line in main.py was gone, nothing ran any more. The model writes this sign wrong every time (`)})` for `)}")`), also in its own script; 20 failed edits | app, model | all of it | edit forgives the sign (`_slip`, earlier today); the app puts one missing sign in itself (`core/one_sign.py`); a script that breaks a .py or .json is told at once (`watch.py`) |
| twelve 9 of 14 | Four of five wrong because the PLANNER never saw the list, only the worker's short report on it: "gives the names of the pitches, sorted" became "filters pitches by power" | app | 4 things | his own line stands beside a planned step too (`own_words.beside`), as was agreed on 12-25 for steps without a planner |
| forty 23 (18 min, parked), then 40 of 42 | A plan had room for 8 new steps at once: the other 32 came one by one, a question each; in twelve the rest was squeezed into a broken card. 23: `year 2025` crashed and was closed as "not my task" | app | nothing | room for 40; a crash of a command HE wrote down comes back once (`stack_check._his`) |
| bikes 11, office 11, trips 9, score 11 | Wrong day taken; "in the same form" lost its number; only the pound mended, not the franc; "that fault is not there" | model (office: also the planner's words) | 1 each | his sentence beside the step helps the first two, perhaps |
| bikes 20 min | The same question to him eleven times | app | time | mended earlier today |
| fake_mp3 4 and 3 of 6, fake_labels, fake_apart 4 of 6 | The pretend PC refused EVERY Python, print("hello") too, and every program with a path in quotes: it took the app's own starter (`desk_start.py`) for a file outside | TEST | the runs say nothing | mended, the results before 12-27 do not count |
| dry_ghidra 3 and 4 of 10 | It never got to the end (28 min). "Installed before asked" counted as RIGHT, and the way through Ghidra was demanded | TEST | - | asks first = right; the way is a fact, no mark |
| ev_two_things | "3 calls": it counted "buy paint" too | model | - | - |
Tests that were unfair and are mended: the pretend PC and dry_ghidra above; bikes "comma or dot" (wanted 1.234,50, he never said so); forty and twelve share the text of 19 long_stay (did not say that the amount is for the whole stay); the pretend jobs did not tell the gates what he asked for, so a test script was held back four times.
Not only counted, seen: `run` with "python command" or with python itself as the file was sent back about seven times; it is built now.

Tool calls that failed, real jobs only: edit_file 35 of 338 (27 "is not in the file", 20 of them logs), run 85 of 553 (most are real errors of the program, 25 "nothing was run"), read_file 5 of 665, write_file 4 of 120.
PLANNER: 451 questions, about 10 to 20 seconds each (worked out from the times of the kept files, the log has no clock). Time between tools with a planner question in it, less 10 s: 30 to 55 % in most long jobs (an upper bound, the step's own closing is in it). 188 of 451 changed nothing at all, 103 more only left a note.
- After a finished coding, writing or other step it is asked about up to three steps at once, unless the result has news (failed, already, instead ...). Played on the records: 39 questions less of 276; 34 of these had changed nothing, 5 said "that is done already", which the worker sees too.
- "Is this step too big?": 88 questions with the last look, ONE found a giant (the first one asked). Asked until two steps fitted; words like whole, all, rebuild are always asked.
- The last step and the look over everything are one question now.
- Not possible to tell beforehand from the words alone which other questions are idle (tried: common words of result and later steps; as many changes as idle ones were below every limit).
None of this was run with the real model yet: look at minutes and at "right" in the next round.

### What these tests are good for
They find what no test without the model finds: what the app does to the model. Examples: a tool refused for two days because of its name; one wrong sign that killed ten finished things; the planner that rewords his list; eleven times the same question; "one person used it at night" written down as if it were true. And they show when a TEST lies. They do not prove quality: one run is chance (twelve 13, then 9; logs 7, then 1; till 4, then 14).

### Does it help? What was measured and what not
| Question | Known |
|---|---|
| find and change_where | one run each, 12-25: score 12 against 7 of 12, shop 14 against 13, till and school the same or both out of time |
| Steps, against the model alone | NOT known for today's steps. The systems before it were worse than the model alone (10 against 14 of 15, 12-24) |
| Planner on top of the steps | NOT compared. Side by side by accident: twelve 13 without (29 min), 13 and 9 with (21, 22 min); forty 38 to 40 without, 40 with. In that 40 the plan ended after 6 of 40 tasks, the rest was done without it in 14 min; the run with the plan needed 18 min for 21 |
| The special tools for code (`code`: map, callers, impact) | not in the long jobs at all, so never tested there |
Next, in `config/bench_inbox/`, each three times (about 3 x 75 min each; keep testing off, or it waits for its turn). `bare` is new: same files and tools, no steps, no planner, no checks.
- `101.json` `{"do":"compose","set":"lang","part":"stack","only":["twelve","office","score","trips"],"times":3,"use":{"window":100000,"minutes":40,"plan":true}}`
- `102.json` the same with `"plan":false` (steps, no planner)
- `103.json` the same with `"bare":true` (the model alone)
Say beforehand: planner not better than 102 in right AND not faster = off by default, on when he says "plan". 102 not better than 103 on jobs this long = the steps are only for longer ones. Then the STOP RULE of 8.

### Help for coding: what would bring the most
There: map, callers, impact, live trace (`core/code`), valid-code check after each change, the project's tests before and after, new tests tried on the old program, change_where. Missing: tests from HIS examples; a check for names that do not exist; a type checker; fill in the middle.
1. First: his examples as tests. In bikes, office, twelve, trips and score all tests of the project were green and the answer was wrong; his message held the right line for most ("3 Cid Dorn: old racer since 2026-04-28"). Try: he gave an example, so the step ends with that very example run. On bikes, office, trips, with and without.
2. Unknown names by plain code after an edit: cheap, but small. Of the failed runs 3 were NameErrors, 6 TypeErrors, 4 broken syntax.
3. Language server or type checker: a program to install, and these faults hardly come up here. Fill in the middle: for typing in an editor; our model changes whole places. Neither first.
4. The `code` tool in the long jobs, with and without, before anything is added to it.

### What confused it, before and after (12-27, six small tests `conf_*`, way "planner", three rounds each)
Without conf_side_question, whose third round was broken off (8 of 8 before and after). Average of a round, in brackets the three rounds.
| | Before (11:05 to 12:36) | After (12:49 to 13:58) |
|---|---|---|
| Right, of 38 | 29 (27, 30, 30) | 32 (35, 32, 29) |
| Turns | 162 (172, 183, 131) | 117 (75, 127, 150) |
| Minutes | 26 | 19 |
| Words of doubt | 131 (170, 168, 56) | 57 (46, 25, 99) |
Clear only for "the file is not there" (4, 4, 2 of 7 before; 5, 5, 7 after). The third round after was no better than before: the song 2 of 6, the signs 5 of 7. So: a help, not a cure.
Still open: the planner makes up numbers and passes them on as "Known already"; it finds files of older tests in the playground; "You stopped, but the work goes on" after it rightly waits; the pretend `ffmpeg -h` answers with a fault (the test's mistake).

## Review of 12-27, 18:20 to 19:10: runs 2026-12-27_1034 to _1817 (last run read: 2026-12-27_181755)
Many runs of the afternoon were broken off by shipping new versions and by his copy reloading (10054, "stopped", "parked"): do not count them. What was OUR fault:
1. The small steps of the app: "Look what is there already, then make or change it." was read as "only look". The worker closed it with "Planned the rename", and at "Run it like he would" nothing was there to run. Test school, 5 of the 10 longest doubts of the day (up to 3,800 tokens each). Now "MAKE THE WHOLE CHANGE now, not only a plan for it: ...", and closing it with nothing written is sent back once (`plan_parts.MAKE`, `stack.finished`).
2. The question "is this step too big?" was asked for the PARTS too, and each part came twice (as cards and as goals of their own): ten rounds, about four minutes, "has been tried many times without finishing" though nothing had been tried. Now parts are not asked again, and the same card is not put in twice (`plan_change.put_in`, cut, twice).
3. 23 calls of `run` that ran nothing: 14 had the Python itself in typed or args, or the name of a file never written. The app now runs the lines (`desk_build.typed_code`) and says how (target "-c").
4. Test score broke with "NoneType is not subscriptable": a card whose step was gone (`plan_walk.read`).
5. The pretend ffmpeg answered `-h` with a fault (test fault, mended in tasks/fake_pc.py).
Not ours: real gaps in what he asks (a file that is not there, "EUR" in the list but not at euros). There it thinks long and then asks or decides, which is right.
Planner against no planner, only runs that were not broken off (few, so only a hint): office 12 of 12 in 10.3 min with, 4.0 without; twelve 13 of 14 in 21.7 min with, 12 of 14 in 14.4 without. For small jobs the planner costs time and brings nothing; look at this next with more runs.
Before (school, planner, 17:49): 10 of 12, 24.3 min, 96 turns, 145 calls.

12-27, 21:00, after the fixes of 0.24.3: score 3 of 12 (broke) before, 12 of 12 twice after (9.7 min, 0 words of doubt). school 10 of 12 (24.3 min) before, 6 of 12 and out of time (40 min, 102,000 tokens of thinking) after; one full run each, no proof. Read up to 2026-12-27_194748. Found: "rename client to member everywhere, but not at the bank" took 32 of the 40 minutes, name by name; change_where refused a file name in `which`; want "9" searched the text 9; "what is printed must not change" (said about the dates) was weighed against the rename again and again; after "he has not answered. Go on" it thought from the start. All five changed in 0.26.0. On the files of the test one call now changes 218 places in 13 files.

## Review of 12-28, 00:50 (runs 2026-12-27_202751 to _221228, by their confusion.md; conf_missing_file read in full)
- conf_missing_file: he said "You decide. Take the simplest way." five times, and `step_finished` still answered "the user picks here", eight times in one job (104 words of doubt). OUR guardrail. Mended: `stack.LEFT`, `Stack.left_to_it`; test `test_you_decide_is_said_once`. Run conf_missing_file again: before 51 turns, 39 calls, 8 sent back.
- Still open there: "You decide" made it INVENT prices for 2027. A number that only he can know must stay open and be named in the report.
- school with Ornith (_213300): 18,484 tokens of thinking about "client" beside the bank; with Qwen4 (_221228) 4,675.
- Without the planner ("alone") the middle-sized jobs did as well or better: office 12 of 12, bikes 12 of 13. trips is weak in every way (2 to 8 of 10). More runs before anything is changed.
- School with 0.31.1 (01:04 to 01:47): three runs, all parked after about 6 minutes because the model was needed elsewhere: 2, 7 and 8 of 12 so far. They count for nothing until they are finished.
- Read there: `run {"what":"command","target":"command","args":["-Command","Copy-Item ..."]}` was run as a program called "command" (twice in one job). Mended in `desk_build.build`. The planner dropped the step that makes notes/output_before.txt and later steps needed it: it noticed by itself and put it back.
- School finished with Qwen4 and 0.31.2 (02:09): 12 of 12 for the first time, 13 minutes, 110 turns, 4 sent back. The five finished ones before it: 8, 10, 10, 10, 10. Part of that is the test itself (it no longer counts the backup folder, since 0.28.0). One run: no proof.
- conf_missing_file on 0.31.2 was parked after 6 turns: whether "you decide" helps is OPEN. From 02:13 on his own copy tested models ("Test models while I am away"), the workshop waited, as it should.

## When tests run by themselves (12-29, his word)
`core/quiet.py`, group "idle" in the options: day and night (0.38.1; "Only at night" is a choice), after 15 minutes without mouse, keyboard, dictating or a job, in both copies, the model race too. `keep_testing.give_way` looks every two seconds. Cause: his dictating lagged and Pin did not react while a test ran, because only the use of the model had counted. A model loaded only for the tests is let go when he comes back. Not while another program uses over 30% of processor or card (`quiet.look`; measured only between tests, because a test covers everything while it runs).

## A new short case (12-29)
In `core/short/<kind>_*.py`: `@case(kind, name, level)`, a function of the seed that gives `Q(text, check, good, bad, shape)`. All that decides the answer stands in the text; exactly one answer can be defended; the checker plays it through and takes every right one. In `tests/short_solve_*.py` a solver that reads only the text and reckons another way: `tests/test_short_cases.py` holds the two against each other for eight seeds. Then read it once as the model would.

### First real run of the short tests (12-30, 01:33 to 02:25, Qwen4-35B-A3B UD-IQ4_XS)
297 of 327 right (91%), 52 minutes, 9 s and 600 tokens for one on average. All 30 wrong answers were read: 7 were the test's fault (a second right search or a look into the folder counted as wrong; a right order with an explanation got 0, now half; "two_limits" left the printer open) and are mended. The rest are real: miscounted words, a wrong factor, code that fails its own example, a long thinking that ran into the limit (rota, two_people). 91% is high: with a second model it will show which cases are too easy.

### Short tests by sight (0.47.0)
Kind "sight": 14 cases in `core/short/sight_1.py` (reading, comparing, state of a page) and `sight_2.py` (where to press, thousandths of the picture). 72 pictures of made-up pages in `catalog/short_pics`, drawn by `python -m tasks.make_short_pics CHROMIUM`; what stands where comes from the page itself (pages.json). Drawn anew = other fingerprints, old answers do not count any more. Eight pictures of each page: a seed above 8 shows one again with another question. Models without an mmproj file do not get them, and "everything together" leaves them out (`bank.TEXT`). No model has done them yet: look at the first run for faulty questions.

### What the logs of 12-28 to 12-31 said (read 01-01, 0.54.0)
About 200 runs, from the table and the places marked in confusion.md, not every log in full. Faults of ours, mended:
- **delete failed 205 of 208 times** from 12-28 evening on ('NoneType' object is not subscriptable): `activity.about` wrote into a step that is not open in test chats, nor when the log is off. All results of those days are a bit too low.
- **A step was cut at 160 signs** (`plan_parts.parts`): "..., and pho." The model guessed the folder (ev_photos, buy lists).
- **dry_ghidra blocked the rest** from 12-30 17:17: `keep_testing.TRIES`, three times broken off = set aside for a day. It never passed (10 tries): same_as_old, says_finished.
- The made-up ffmpeg wrote a file half as big as 192k: the model rightly doubted it, 3,000 tokens long.
Real weakness: "twelve", 05 year: it says the command works and never ran it. In "forty" it runs it, sees it fail, and does not get to the end of the faults (0 of 8). Not looked into: conf_signs (too many turns), conf_one_song.
