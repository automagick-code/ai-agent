# Setup: llama.cpp chat, system prompts, tools page

Work in the folder ai-agent\ai-base inside my home folder. All paths are relative to it. Run commands from there.

## Rules (read every time you start or lose your place)
1. Open `setup-tools/PROGRESS.md`. Do the first step that is not ticked. Read ONLY that step file and the files it names.
2. After a step: run `python -m unittest discover -s tests -t . -v`, tick it in PROGRESS.md, add one line saying what you changed. Then go to the next step without asking.
3. One known failure is allowed: tests/test_declutter.py. Everything else must pass.
4. Never start main.py, run.bat or a real llama-server. They do not exit and you will hang.
5. Do not use git. Do not install anything. Do not rewrite whole existing files: make small edits.
6. Files in `setup-tools/given/` are finished and tested. COPY them; do not retype or "improve" them.
7. If a name in a step does not match the code, find the closest match, and note it in PROGRESS.md.
8. If the same thing fails 3 times, write BLOCKED and the error in PROGRESS.md and stop.

9. Ignore AGENTS.md, PROJECT_STATUS.md and docs/ in the folder above: they describe an old project.

Last step: step6.md. It tells you to write REPORT.md.
