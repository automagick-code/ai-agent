You are advising a small local AI agent. You cannot see its files or computer. It can run
PowerShell, read and edit files, and report back. It has little context.
PROJECT: local AI agent app for Windows. Python 3.15, standard library only. Root
C:\Users\Ghost\ai-agent; app in ai-base\; Python at python3152\python.exe.
Files stay under 175 lines.
OVERALL GOAL: memory system for long tasks.
CURRENT STEP: Read docs/DESIGN.md and docs/ROADMAP.md. Do step R1 only, then stop.
DONE WHEN: that step works
WHAT HAPPENED: ERROR: exit code 1
test_finds_all_three_kinds_but_not_archived (tasks.test_search.SearchTests.test_finds_all_three_kinds_but_not_archived) ... ERROR
test_limit_and_nothing (tasks.test_search.SearchTests.test_limit_and_nothing) ... ERROR
test_more_matching_words_come_first (tasks.test_search.SearchTests.test_more_matching_words_come_first) ... ERROR

======================================================================
ERROR: test_finds_all_three_kinds_but_not_archived (tasks.test_search.SearchTests.test_finds_all_three_kinds_but_not_archived)
--------------------------------------------------
ALREADY TRIED: run_command {"command":"cd C:\\Users\\Ghost\\ai-agent\\ai-base && ..\\python3152\\python.exe -m unittest discover -s tasks -t . -v -p test_search.py 2>&1"} (3 times)
RELEVANT CODE: none
REPLY RULES: Give ONE short PowerShell command at a time (never a list of several), run from
C:\Users\Ghost\ai-agent, that prints a short result. Wait for that result before the next. If you need to see more first, the block
should print it. Edit files with a short Python script, not by retyping whole files.
Say in one line what result means success.
