# This project ("ai agent")
A local AI agent app for Windows. The code is in `ai-base/` (app) and `agent_memory/` (memory, not yet connected).
On the owner's PC it is at `C:\Users\Ghost\ai-agent`.

## Rules for any model working here
- This is WINDOWS. Do not assume Linux commands. To copy, move or delete files, prefer a short Python line
  (`shutil.copy2`, `shutil.move`) over shell syntax.
- If a command fails twice the same way, change approach. After 3 failures, stop and write BLOCKED.
- Never read a big file whole. Search first, then read the part you need.
- Files stay under about 175 lines, one job each. Python standard library only.
- Test from `ai-base`: `python -m unittest discover -s tests -t . -v`. No GUI launch, no real model.
- Put scratch files outside the project, and remove what you create.
- Never put API keys or a personal email in the repo (it is public).
- `_old/` is retired material. Do not read it.
