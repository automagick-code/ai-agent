import sys
sys.path.insert(0, r"C:\Users\Ghost\ai-agent")
import tempfile
from pathlib import Path
from agent_memory import db
db.set_path(str(Path(tempfile.mkdtemp()) / "m.db"))
db.init_schema()
from agent_memory import tasks, memory, events
from agent_memory import search
project = tasks.create_project("p")
goal = tasks.create_goal(project, "g")
tasks.add_task(goal, "Repair the printer driver")
events.log_event("error", "long output", goal_id=goal, summary="printer not found")
memory.memory_write("lesson", "a", "printer driver lives in D:/drivers", scope="global")
old = memory.memory_write("lesson", "b", "printer is on USB", scope="global")
memory.memory_archive(old["id"])
print("printer driver:", search.search_all("printer driver"))
