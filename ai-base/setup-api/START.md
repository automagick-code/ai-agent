# Setup: API page (request list). Do this AFTER setup-tools is finished.

Work in the folder ai-agent\ai-base inside my home folder. All paths are relative to it. Run commands from there.

## Rules (read every time you start or lose your place)
1. Open `setup-api/PROGRESS.md`. Do the first step not ticked. Read ONLY that step file and the files it names.
2. After a step: run `python -m unittest discover -s tests -t . -v`, tick it, add one line saying what changed. Go on without asking.
3. Only allowed failure: tests/test_declutter.py.
4. Never start main.py, run.bat or a real llama-server (they never exit). Never download a real model.
5. No git. No installs. Make small edits to existing files unless a step says "replace".
6. Files in `setup-api/given/` are finished and tested. COPY them; do not retype or change them.
7. Ignore AGENTS.md, PROJECT_STATUS.md and docs/ in the folder above: they describe an old project.
8. If a name does not match the code, use the closest match and note it. Same failure 3 times: write BLOCKED and stop.
