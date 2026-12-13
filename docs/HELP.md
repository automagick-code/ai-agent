# Asking for help (instead of giving up)

Ask when: the same thing failed twice, you don't understand the step, or the user says a
finished feature does not work.

## What you do
Write the request below, filled in, inside ONE code block so the user can copy it. Under 60 lines,
plain text to paste (many free models turn big pastes into files or refuse uploads). Also save it
as help\request.md. Then stop and wait. Keep it short: real error lines and only the code that matters.

    You are advising a small local AI agent. You cannot see its files or computer. It can run
    PowerShell, read and edit files, and report back. It has little context.
    PROJECT: local AI agent app for Windows. Python 3.15, standard library only. Root
    C:\Users\Ghost\ai-agent; app in ai-base\; Python at python3152\python.exe.
    Files stay under 175 lines.
    OVERALL GOAL: memory system for long tasks.
    CURRENT STEP: <id and title from ROADMAP.md>
    DONE WHEN: <copy from the task file>
    WHAT HAPPENED: <what I did, exact error, what the user saw>
    ALREADY TRIED: <list>
    RELEVANT CODE: <file names and the few lines involved>
    REPLY RULES: Give ONE short PowerShell command at a time (never a list of several), run from
    C:\Users\Ghost\ai-agent, that prints a short result. Wait for that result before the next. If you need to see more first, the block
    should print it. Edit files with a short Python script, not by retyping whole files.
    Say in one line what result means success.

## When the answer comes back
Run the command, read the output. If it worked, continue the step. If not, ask again with
the new output added to ALREADY TRIED. After 3 rounds with no progress, tell the user plainly
what is blocking and suggest a different helper model.
