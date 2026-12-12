# Task 2: switch it on in the Agent chat (do only after Task 1 passes)
Read first, only these: tasks/test_longmode.py, core/longtask.py, web/api_agent.py, core/app.py, static/js/tools.js

1. New file core/longmode.py: wrap(task, specs, execute, fit) returns (specs, execute, fit).
   - specs: the old list plus tools make_tasks (tasks: list of strings) and finish_task (finding: one short
     sentence), written in the same format as core/agent_tools.py, with clear descriptions.
   - execute(name, args): handles those two with task.plan / task.finish, passes others to the old execute.
   - fit(messages, specs): old_fit(task.trim(messages), specs).
2. web/api_agent.py, run(): if the setting long_task is on, keep one LongTask on app (database
   app.base/"config"/"memory.db"), call start() with the newest user message only when it has no goal yet
   or every task is done, then use wrap() BEFORE the "if not specs" check.
3. Add setting long_task (default False) and a "Long task" checkbox next to the other tool switches.

Done when this passes: ..\python3152\python.exe -m unittest discover -s tasks -t . -p test_longmode.py -v
and the old tests still pass: ..\python3152\python.exe -m unittest discover -s tests -t . -v
If the same test fails 3 times, stop and write BLOCKED with the error.
