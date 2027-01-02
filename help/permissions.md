<!--
page: Permissions
opens: Permissions
files: core/policy.py, core/downloads.py, core/act_rules.py, core/send_rules.py, core/danger.py, core/kinds.py, core/places.py, core/permissions.py, core/guard.py, core/guard_limits.py, core/once.py, core/held.py, core/asking.py, core/grants.py, static/js/askbox.js, core/important.py, static/js/perms.js
-->
# Permissions

What the model may do by itself, when it asks you, and what can be undone. The rules are kept by the program, not by the model. The model can suggest a change of a setting, but nothing changes without your click.

## On and off
Everything is a switch. **On:** the model just does it. Copies are kept, so that you can undo it. **Off:** it has to ask you.

It does not ask about every little thing. First it is told that you would rather not have it done. Only when it is important for the job does it ask, and you see its reason.

## When it asks you

| Button | What happens |
|---|---|
| Once | It runs now. For mouse and keyboard: until the answer is finished. For a website: in this chat |
| In this project | The same thing runs without asking in this project |
| Always | The same thing runs without asking everywhere |
| No | It is not done |
| Later | The job goes on without it. The question waits under "Waiting for you" |

"Always" and "In this project" count for exactly what was asked: this command, this file, this website, this program. Never for the whole row. They count whatever the switch says. You find them under "What you allowed for good", and websites and programs in their own lists under Computer use.

Click **Say something with it** to write to the model: "take another program", "explain it better". "Send only this" does not run it, the model does it your way. Write "never ask about this" and press No, and it never asks about it again.

**No answer in time?** The job goes on without that step. Your yes still counts hours later: it is done then, and the chat goes on.

## Downloaded files
Symphony writes down what came from outside: the website, the page, when, what for, and who signed it. **Run downloads** is off at first. The question shows all of this, so that you can judge it. "Always" counts for exactly this file; when it changes, you are asked again.

**Texts, lists, web pages, tables, pictures and PDFs are no programs:** your model opens and uses them without a question. Only when a command would start such a file, or turn it into a program, you are asked.

## How it decides
**What the command does.** Symphony reads the command and the script it starts, and looks whether something in it deletes, sends, installs and so on. Each of these has a row. Click its name for its parts, and for lines of your own.

**Where the file is.** Its files (made by the agent itself), your open folders, important files, the rest of the PC, installed programs, Windows, keys and passwords. The strictest switch counts.

## Smart permissions
Off at first. When it is on, a second, short question goes to your model before you are asked: did you clearly order exactly this? "Delete temp.txt" runs without a question, also when the switch is off. A wish, a question or anything unclear is no order.
- Some things it never decides, whatever you wrote: admin commands, the registry, shutting down, money, typing passwords, code straight from the web.
- Paying, closing an account, and the app's own settings always need your click, as long as the switch is off.
- What it decided, with the reason, stands below the switch.

## Important files
Databases, the history of a git project, the program files of a project, and what the project's sheet names. One switch turns all of this off: "Protect files". "Show the important files the app found" lists them. Files under "Locked files" can be read and never changed, whatever else you allow.

## Files it made itself
The model may change and delete these freely. After 7 days such a file counts as one of yours. You can change the number: click the name of the row.

## Undo and trash
- Before a file is changed, a copy is kept. Before and after a command, Symphony looks at the folder, so that also what a command did can be undone.
- Deleted files go to the app's trash, or to the Recycle Bin, as you choose. Both kinds of copies stay 30 days, or until they take 20 GB.
- **Not covered:** folders with more than 60,000 files, folders in the list "No undo", model files, and files over 500 MB that a command wrote over. You can change the list of folders.

## Nobody is there
A timed job does not wait for you. A step that needs your yes is left out and the job goes on. The step is red under Jobs, Activity, and its question stands under "Waiting for you". Press "Always" there, and the next run may do it.

## Known limits
- Symphony reads commands to see what they do. That catches mistakes and most bad ideas, not every trick. What a program does by itself after it was started, it can not see.
- A website or a document can hold text that tries to give the model orders. Such text is marked as not coming from you, and your switches count all the same. It is still wise to keep "Send out" off.

## Good settings to start with
Leave everything as it comes. Installing, admin commands, the registry and sending things out are off. If it asks too often about one thing, press "Always" there.
