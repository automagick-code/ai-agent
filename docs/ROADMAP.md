# Memory system roadmap. Tick only after the user confirms it works.

## Now (independent; one commit can hold all of them). Files in docs\tasks\
- [x] A Fix long-task trim, remove leftover files
- [x] B Show the Long task checkbox (check B after A)
- [x] C Chats survive a restart
- [x] D Model remembers tool steps; says why it stopped
- [x] E Run log docs\last-run.md
## Next: able to get help
- [ ] M2 `ask_for_help` tool: "request help" shows a filled HELP.md request in a code block.
- [ ] M3 After 3 identical failures the agent writes a help request instead of the BLOCKED error.
## You can see what it is doing
- [ ] M4 Goal/task panel in Chat, with "New goal". Tasks tick off while it works.
- [ ] M5 "What the model sees" button: shows the exact text sent last.
- [ ] M6 Goal and tasks survive closing and reopening the app.
## Memory that helps
- [ ] M7 One task list only: the old `plan` tool is hidden while Long task is on.
- [ ] M8 Each finished task saves a short finding; its raw steps leave the prompt.
- [ ] M9 Notes and standing rules (with reasons) stored in agent_memory and always recalled.
- [ ] M10 Keyword recall of past facts and command fixes for the current task only.
- [ ] M11 "Where I left off" record written before old steps are dropped.
- [ ] M12 Prompt built with agent_memory build_context; a 50-step job still states its goal.
- [ ] M13 Memory screen: search, edit, pin, size, clean up with preview.
## Smarter (refine after using the above)
- [ ] M14 Tool limits shown to the model before use; clear errors when broken.
- [ ] M15 Project nicknames; file index so big files are searched, not reread.
- [ ] M16 Help request sent automatically to another model (API key), answer fed back.
Full wishes: user's design file memorymanagement.txt (search it, never read it whole).

## Not memory (later)
Better settings configuration writer; automated speed benchmark/tuner; full Model Hub web page;
tool editing by the agent; security reviewer; MCP; per-job model roles.
