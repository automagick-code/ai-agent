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
