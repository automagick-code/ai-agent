# Task 1: the long-task memory engine
Create ONE new file: core/longtask.py (under 100 lines, standard library only).
Read first, only these: tasks/test_longtask.py, agent_memory/API.md, agent_memory/tasks.py, agent_memory/db.py
(agent_memory is one folder ABOVE ai-base; add that folder to sys.path).

class LongTask(db_path): uses agent_memory for storage (db.set_path, db.init_schema).
- start(goal): new project and goal.
- plan(titles): add the tasks, make the first active, return note().
- finish(finding): complete_and_advance the active task, return note().
- note(): "Goal: X", then one line per task: "[DONE] title -> finding", "[NOW] title", "[TODO] title".
  With no tasks yet, a line telling the model to call make_tasks first.
- trim(messages): return a NEW list. Keep everything before the first user message, then that message with
  the note added under a fixed marker line (replace an old note, never stack them), then only the messages
  after the last finish_task call and its tool results (all messages if there is none). Do not change the input.

Done when this passes (run from ai-base): ..\python3152\python.exe -m unittest discover -s tasks -t . -p test_longtask.py -v
Change no other file. If the same test fails 3 times, stop and write BLOCKED with the error.
