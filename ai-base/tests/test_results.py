"""12-20 memory: durable results of jobs (core/workplan/results.py), kept and matched by the app."""
import tempfile
import unittest
from pathlib import Path

from core import memo
from core.workplan import results, jobs
from agent_memory import db


class Cards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        memo.open_db(Path(self.tmp.name))
        results.open_db()

    def test_match_replace_and_tidy(self):
        a = results.save("research", "Which decompiler tools work for a Windows exe written in C++?",
                         "Ghidra is free and strong; IDA is paid. Pick Ghidra.", ["https://ghidra-sre.org"])
        results.save("research", "What is the late fee rule the team decided?", "0.25 per day, capped at 5.00; children free.", [])
        got = results.match("Install the decompiler we picked for the C++ exe")
        self.assertEqual([r["id"] for r in got], [a])
        self.assertEqual(results.match("What fields does a Book have?"), [])
        b = results.save("research", "Which decompiler tools work for a Windows exe written in C++ today?", "Ghidra 12 is out now and is still the free pick.", [])
        self.assertEqual([r["id"] for r in results.match("decompiler for a C++ windows exe")], [b])   # the newer one replaces it
        results.tidy("2099-01-01")                                        # loose cards nobody used go
        self.assertEqual(results.listing(), [])

    def test_projects_fall_asleep_and_match_only_inside(self):
        results.save("advise", "Should the shelf use JSON or SQLite for saving?", "Keep JSON: tiny data, whole-file writes.", [], project_id=7)
        with db.conn() as c:
            c.execute("UPDATE wp_results SET last_used='2020-01-01'")           # unused for years: the project is asleep
        self.assertEqual(results.match("JSON or SQLite for saving the shelf?"), [])
        self.assertEqual(len(results.match("JSON or SQLite for saving the shelf?", project_id=7)), 1)
        self.assertEqual(len(results.listing()), 1)                       # asleep, not deleted

    def test_bench_scope_is_apart(self):
        results.save("research", "What is the late fee rule the team decided?", "0.25 per day, capped at 5.00.", [], scope="bench")
        self.assertEqual(results.match("late fee rule the team decided"), [])
        self.assertEqual(len(results.match("late fee rule the team decided", scope="bench")), 1)
        results.forget_scope("bench")
        self.assertEqual(results.match("late fee rule the team decided", scope="bench"), [])


if __name__ == "__main__":
    unittest.main()
