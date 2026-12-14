import tempfile
import unittest
from pathlib import Path

from core import memo  # noqa: F401  (puts agent_memory on the path)
from agent_memory import db, events, memory, tasks

try:
    from agent_memory import search
except ImportError:
    search = None


@unittest.skipIf(search is None, "agent_memory/search.py not written yet")
class SearchTests(unittest.TestCase):
    def setUp(self):
        db.set_path(str(Path(tempfile.mkdtemp()) / "m.db"))
        db.init_schema()
        project = tasks.create_project("p")
        goal = tasks.create_goal(project, "g")
        tasks.add_task(goal, "Repair the printer driver")
        events.log_event("error", "long output", goal_id=goal, summary="printer not found")
        memory.memory_write("lesson", "a", "printer driver lives in D:/drivers", scope="global")
        old = memory.memory_write("lesson", "b", "printer is on USB", scope="global")
        memory.memory_archive(old["id"])

    def test_finds_all_three_kinds_but_not_archived(self):
        found = search.search_all("printer")
        self.assertEqual({r["type"] for r in found}, {"task", "event", "memory"})
        self.assertEqual(len(found), 3)
        self.assertEqual(set(found[0]), {"type", "id", "text"})

    def test_more_matching_words_come_first(self):
        self.assertIn("driver", search.search_all("printer driver")[0]["text"])

    def test_counts_hold_when_times_are_equal(self):
        with db.conn() as c:
            for table in ("tasks", "events", "memories"):
                c.execute(f"UPDATE {table} SET created_at='same'")
        found = search.search_all("printer driver")
        self.assertNotEqual(found[0]["text"], "printer not found")
        self.assertEqual(found[-1]["text"], "printer not found")
        self.assertEqual(len(found), 3)                 # the archived memory stays out

    def test_limit_and_nothing(self):
        self.assertEqual(len(search.search_all("printer", limit=2)), 2)
        self.assertEqual(search.search_all("zebra"), [])
        self.assertEqual(search.search_all(""), [])
