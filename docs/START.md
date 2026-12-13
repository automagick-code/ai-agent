# START HERE (every model reads this first, then only your task file)

## What we are building
A local AI agent app for Windows, run by a person who is not a coder (no command line, GUI only).
Current top goal: a MEMORY SYSTEM, so the agent can work a long job without losing the goal,
without rereading everything, and can ask for help when stuck.

## Your role
You are the builder. You do ONE step from docs/ROADMAP.md at a time, described in docs/tasks/.
You have limited context. Never read a whole file if a search or a part of it answers the question.

## Where things are (C:\Users\Ghost\ai-agent)
| Path | What |
|---|---|
| ai-base\ | the app. core\ = engine, web\ = API, static\ = screens, tests\ and tasks\ = tests |
| agent_memory\ | memory library (SQLite). See agent_memory\API.md before using it |
| python3152\python.exe | the Python to use (standard library only, install nothing) |
| runtime\ | llama.cpp llama-server. Keep the server path in Settings BLANK |
| Models\ | GGUF models (the folder set in app Settings; hub\models--org--name\snapshots\...) |
| ai-base\config\ | saved data, memory database. Never put it in git |
| docs\ | these instructions |
| _old\ | retired. Do not read |
PC: RTX 3060 12 GB, 32 GB RAM. Usual model: Qwen3.6-35B-A3B.

## What already exists (do not rebuild)
- core\agent_loop.py (model <-> tools loop), core\agent_tools.py (tools), web\api_agent.py (joins them).
- core\longtask.py + core\longmode.py: "Long task" mode (checkbox on the Tools screen).
- core\lessons.py: user notes, learned command fixes, `plan` tool. core\roles.py: role prompts.
- core\context_budget.py: drops or summarizes old messages when context fills.
- agent_memory: tasks, memories with search, events, continuation records, context builder.
  Only its task part is used by the app so far.

## Design decisions (do not change without asking the user)
- Files under about 175 lines, one job each. Engine and screens stay separate.
- Normal chat mode must keep working with all memory features off.
- Prompt order: fixed rules and tools first, then goal/tasks/facts, then current steps (keeps the cache).
- Drop old material from the prompt, but do not delete stored data.
- Safety rules are user settings, not hardcoded.
- The repo is public: no API keys, no email.

## Run tests (from C:\Users\Ghost\ai-agent\ai-base, PowerShell)
    ..\python3152\python.exe -m unittest discover -s tests -t . -v
    ..\python3152\python.exe -m unittest discover -s tasks -t . -v
Tests use no real model and open no window.

## Stuck?
If the same thing fails twice, or you are unsure what the step means: follow docs/HELP.md.

## Finishing a step
1. Run both test commands.
2. Tell the user what to click and what they should see (the task file says).
3. Only after the user says it works: tick the step in ROADMAP.md and delete its task file.
4. If the instructions were wrong or incomplete, fix them and add one "Changed:" line saying why.
5. Never commit or push. The user does that in GitHub Desktop.
