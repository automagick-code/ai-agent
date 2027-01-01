<!--
page: Permissions
opens: Permissions
files: core/policy.py, core/act_rules.py, core/send_rules.py, core/danger.py, core/kinds.py, core/places.py, core/permissions.py, core/guard.py, core/guard_limits.py, core/once.py, core/held.py, core/important.py, static/js/perms.js
-->
# Permissions

What the model may do by itself, when it asks you, and what can be undone. The rules are kept by the program, not by the model. The model can suggest a change of a setting, but nothing changes without your click.

## The five answers

| Answer | What happens |
|---|---|
| Yes | It runs. Copies are kept, so that you can undo it |
| Think twice | The first try is not run. The model is told what is special about it, and has to give a reason to try again. You need not click |
| Ask me | A box in the chat |
| Put on my list | It goes on with other work, and you decide later |
| No | It is refused, and the model is told why |

## How it decides
Before a step runs, Symphony looks at three things. **The strictest one counts.**

**1. The whole group.** Reading, changing, deleting, running commands, the web, mouse and keyboard. Each can be On, Ask or Off.

**2. What the command does.** Symphony reads the command, and the script it starts, and looks whether something in it deletes, sends, installs and so on. Each of these has a row. Click its name to open its parts: you can allow installing and refuse uninstalling.

**3. Where the file is.** Files it made itself, your opened folders, important files, the rest of the PC, installed programs, Windows, keys and passwords. Each has its own answer for reading, changing and deleting.

An example: "delete old.txt" in your documents. Deleting is On, the command row says Yes, but "Elsewhere on this PC, delete" says Think twice. So the model has to give a reason first.

**Try it:** type a command or a path into the box on the page, and it says what would happen. Nothing is run.

## Your own lines
Click the name of a row, such as "Send out", and add a line: words that stand in the command, and what counts then. A line can count for good, until a day, or for so many times. Your line goes before the row, also when it allows more.

## Smart permissions
Off at first. When it is on, a second, short question goes to your model before a box comes: did you clearly order exactly this? "Delete temp.txt" runs without the box. A wish, a question or anything unclear brings the box as before.
- Some things it never decides, whatever you wrote: admin commands, the registry, shutting down, money, typing passwords, code straight from the web.
- What it decided, with the reason, stands below the switch.

**You have something on No, and ask for it yourself:** then a box can come, "Do it this one time?". This needs Smart permissions. The setting stays as it is, and the model can not bring up this box by itself.

## Important files
Databases, the history of a git project, the program files of a project, and what the project's sheet names. One switch turns all of this off: "Protect important files". "Show the important files the app found" lists them. Files under "Locked files and folders" can be read and never changed, whatever else you allow.

## Files it made itself
The model may change and delete these freely. After 7 days such a file counts as one of yours. You can change the number: click the name of the row.

## Undo and trash
- Before a file is changed, a copy is kept. Before and after a command, Symphony looks at the folder, so that also what a command did can be undone.
- Deleted files go to the app's trash, or to the Recycle Bin, as you choose. Both kinds of copies stay 30 days, or until they take 20 GB.
- **Not covered:** folders with more than 60,000 files, folders in the list "Folders without undo", model files, and files over 500 MB that a command wrote over. You can change the list of folders.

## Nobody is there
A timed job does not wait for you. A step that needs your yes is left out, the job goes on, and the step is red under Jobs, Activity.

## Known limits
- Symphony reads commands to see what they do. That catches mistakes and most bad ideas, not every trick. What a program does by itself after it was started, it can not see.
- A website or a document can hold text that tries to give the model orders. Such text is marked as not coming from you, and rules 1 to 3 count all the same. It is still wise to keep "Send out" on your list or on Ask me.

## Good settings to start with
- **Careful:** leave everything as it comes. Installing, admin commands and the registry are on No, and what leaves your PC goes on your list. Want still more care? Set "Commands that delete" and "Changing files" to ask.
- **It works alone while you are away:** put on "Put on my list" what you would otherwise be asked. Nothing stands still, and you decide in the evening.
