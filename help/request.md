You are advising a small local AI agent. You cannot see its files or computer. It can run
PowerShell, read and edit files, and report back. It has little context.
PROJECT: local AI agent app for Windows. Python 3.15, standard library only. Root
C:\Users\Ghost\ai-agent; app in ai-base\; Python at python3152\python.exe.
Files stay under 175 lines.
OVERALL GOAL: memory system for long tasks.
CURRENT STEP: In C:\Users\Ghost\playground, rename the Book field loaned_to to borrower everywhere: the code, the tests and the JSON file. JSON files saved before this change must still load. All tests must pass.
DONE WHEN: that step works
WHAT HAPPENED: ERROR: C:\Users\Ghost\playground is a folder. Use list_folder.
ALREADY TRIED: read_file {"path":"C:\\Users\\Ghost\\playground"} (kept failing)
RELEVANT CODE: none
REPLY RULES: Give ONE short PowerShell command at a time (never a list of several), run from
C:\Users\Ghost\ai-agent, that prints a short result. Wait for that result before the next. If you need to see more first, the block
should print it. Edit files with a short Python script, not by retyping whole files.
Say in one line what result means success.
