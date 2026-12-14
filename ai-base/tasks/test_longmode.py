import tempfile
import unittest
from pathlib import Path

from core import longmode
from core.longtask import LongTask


class LongModeTests(unittest.TestCase):
    def test_tools_are_added_and_others_pass_through(self):
        task = LongTask(str(Path(tempfile.mkdtemp()) / "m.db"))
        task.start("goal")
        specs, execute, fit = longmode.wrap(task, [], lambda n, a: "other:" + n, lambda m, s: m)
        self.assertEqual([s["function"]["name"] for s in specs], ["make_tasks", "split_task", "finish_task", "use_project", "map_project"])
        execute("make_tasks", {"tasks": ["one", "two"]})
        execute("finish_task", {"finding": "did one"})
        self.assertIn("[NOW] two", task.note())
        self.assertEqual(execute("read_file", {}), "other:read_file")
        out = fit([{"role": "user", "content": "goal"}], specs)
        self.assertIn("did one", out[0]["content"])


if __name__ == "__main__":
    unittest.main()
