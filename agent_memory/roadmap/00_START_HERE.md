# MEMORY MODULE BUILD — START HERE

You are building a small, self-contained Python package `agent_memory/` inside this project.
It gives an agent a task tree, durable memory, an event log, and a context builder, so the
agent never needs a growing chat history. Build it in stages, alone, without asking questions.

## Setup (do first)
1. Create folder `agent_memory/roadmap/` and put the stage files (01_*.md ... 09_*.md) there.
   If they are not there yet, ask the user once to copy them, then continue.
2. Create `agent_memory/BUILD_LOG.md` and `agent_memory/API.md` (empty headings) if missing.

## Rules (read once, follow always)
1. Work ONLY inside `agent_memory/`. Only other edit allowed: add `agent_memory/data/` to `.gitignore`.
2. Python standard library only (sqlite3, json, unittest...). No pip, no npm, no installs.
3. NEVER start a GUI, browser, web server, or the model. Tests are plain `unittest`, headless.
   Only exception: stage 08 may use a tiny server on 127.0.0.1 inside a test.
4. Test command, run from the project root:
   `python -m unittest discover -s agent_memory/tests -t . -v`
   Use the same Python that run.bat uses (the portable one). Plain `python` is fine if it works.
5. Each file stays under 200 lines (split if bigger). Every public function gets a one-line docstring.
6. Think briefly. Write code. Run tests. Do not re-read finished code; use `agent_memory/API.md`.
7. Never delete data rows anywhere in the module (archive instead). Test temp databases are fine.
8. STUCK RULE: if the same test still fails after 3 fix attempts, STOP. Append a BLOCKED entry to
   BUILD_LOG.md (stage, test name, last 20 lines of error, what you tried). Do not keep looping.
   Do not weaken a test to force a pass, unless the stage spec contradicts itself; then log the
   contradiction and make the smallest fix.

## Loop for each stage, in order 01 → 09
1. Open ONLY the current stage file.
2. Build exactly what it lists. Write the tests it lists.
3. Run ALL tests (earlier stages too). All must pass.
4. Append to BUILD_LOG.md:
   `## Stage NN — name — PASS — <date>` then files created, number of tests passing, decisions made.
5. Add new public function signatures to API.md (one line each).
6. Try `git add agent_memory .gitignore` and `git commit -m "memory stage NN"`.
   If git fails, log one line and continue.
7. Open the next stage file. After stage 09, stop.
