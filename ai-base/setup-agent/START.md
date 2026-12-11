# Setup: agent tools (files and web)

Work in ai-agent\ai-base. All paths are relative to it.

## Rules
1. Open setup-agent/PROGRESS.md. Do the first step not ticked. Read ONLY that step file and the files it names.
2. After a step: run `python -m unittest discover -s tests -t . -v`, tick it, add one line to PROGRESS.md.
   Go on without asking. Only the test_declutter error is allowed.
3. Never start main.py, run.bat or llama-server. Do not use git. Do not install anything.
4. Files in setup-agent/given/ are finished and tested. COPY them with a copy command. Never retype or change them.
5. Make small edits only. In this app `$("id")` has NO "#".
6. If the same thing fails 3 times, write BLOCKED and the error in PROGRESS.md and stop.
