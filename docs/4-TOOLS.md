# 4. Tools
The one rule: can it be undone, then do it and keep a copy. Only what can not be undone needs care.

## Permissions (Tools page, tab Permissions)
Three layers, the strictest answer wins. The model can change none of it.
1. Groups: read, change, delete, run, web, mouse and keyboard: allow, ask or off.
2. What a command does (deletes, sends, downloads, installs, admin, registry, git ...): yes, think twice, ask me, put on my list, no. The app reads the command and the scripts it starts to find out.
3. Where a file is (made by itself, opened folders, important, elsewhere on this PC, installed programs, Windows, keys and passwords): the same five answers.
- Think twice: the first call is not run, the model is told what is special and may repeat it with a reason.
- My list: held for the user, the work goes on. No answer to a question on a card after a while: the same.
- Out of the box: installing, admin, registry and power are "no", sending out goes on his list.
- Every refusal says at once that nothing ran, and why.

## Commands: the command desk (`core/desk_*.py`)
The model says WHAT it wants run (tests, a program, a Python file, a command line). The app builds the command, chooses PowerShell or cmd, runs it and mends it when the COMMAND was wrong. When the program or its tests fail, that is the model's work and the desk touches nothing.
- The first word of every answer: WORKED, FAILED, NOT RUN or STILL RUNNING.
- Tests: only the count and the failing ones are shown. Long output is cut in the middle; the whole of it is on disk.
- Time limit 120 seconds, the model can ask for up to 900 (both in the settings) or let it go on in the background. Programs with a window are not waited for.

## Tool cards (`core/cards.py`, `desk_card.py`)
- A program the app does not know is asked for its own help once, before it is used. What it can do goes on its card.
- What went wrong and what helped goes on the card too (`learn.py`): first for this project, everywhere once it helped in a second one. He sees every line and can change or remove it.
- The model can keep a command with blanks (recipe) or a small script as a tool of its own, through the tool `tool`.

## Files
- `read_file` gives numbered lines. A long file comes as a list of what is in it, unless the model says what it wants.
- `find` searches the text of the files and the file names. `change_where` finds, compares and changes many places in one request.
- `edit_file` forgives other spacing. Without the old text it adds at the end of the file.
- After a change the app looks whether the file is still valid code.
- Undo: every changed file is copied first, commands and scripts too (the folder is compared before and after). Deleted files go to the app's trash. Kept 30 days. Not covered: files above 100 MB that a command writes over, and changes outside the watched folders.
- Important files (databases, git, most used code, locked by the user) carry a label: emptying or deleting them is "think twice".

## Code help (`core/code`)
A map of the project ranked by use, who calls whom, what a change may break, and a live trace of what really ran. Python fully, JavaScript roughly. It made the model cheaper and faster in a first comparison, not clearly more right.

## Timers (`core/timers.py`)
Once or again and again: remind, or do a piece of work in a chat of its own. The model has the tool `timer`; the user has the tab Timers. In timed work nobody can say yes, so what needs a yes is held. A timer can also be a CHECK: the app runs a command without the model and tells him when the answer changed, when it works, when it fails, or each time; then the model may do something with it. Or a workflow.

## Notes (`core/notes.py`)
Short texts of the user, for all projects or for one, that go along with every new chat. The model saves one only when asked to remember.

## MCP: tools made by others (`core/mcp`)
Servers are added on the tab MCP. Their tools ask by default. Descriptions that are too long are cut. NOT yet tried with a real server.

## Coding rules (agreed and built 12-25)
1. A new test must fail on the old program. The app keeps the program as it was before the first change. When a step closes and there are new tests, it runs them on that old program in a copy (`core/new_tests.py`). When ALL of them pass there too, it says so, once, with their names. It never refuses: a test may also guard what must stay.
2. About 250 lines in one go at most. A longer program is saved all the same, and the answer says it was a lot and how to do it next time. Refusing would only make the model write it all again.
3. Before making a tool of its own: look up how it is usually done and which program does it, look whether that is here, ask before getting it. A line in the rules every chat gets (`core/stack.py`).
Tests with the real model: see 10.

## Later
- Ways: a card holds a first way, a second way and how to see that it worked (example: Ghidra from the command line, again with a longer time limit, then by its window). When one fails the app takes the next.
- Undo for installs. Secrets by name, never seen by the model. Permissions for one project.

## Research, how much
"a little research" = a third of the pages and a quarter of the time, "in-depth" or "extensive" = two and a half times the pages and twice the time; "read 25 pages", "at most 90 minutes" always win. It counts for the research steps of a plan too. The report's name comes from the question and the day, in `research/` of the project.
