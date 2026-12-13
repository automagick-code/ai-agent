import tempfile
import unittest
from pathlib import Path

from core.longtask import LongTask


def step(name, n):
    return [{"role": "assistant", "content": "", "tool_calls": [
                {"id": str(n), "type": "function", "function": {"name": name, "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": str(n), "content": f"result {n}"}]


class LongTaskTests(unittest.TestCase):
    def setUp(self):
        self.task = LongTask(str(Path(tempfile.mkdtemp()) / "m.db"))
        self.task.start("Fix the bug")
        self.base = [{"role": "system", "content": "rules"}, {"role": "user", "content": "Fix the bug please"}]

    def test_note_before_planning(self):
        self.assertIn("Fix the bug", self.task.note())
        self.assertIn("make_tasks", self.task.note())

    def test_tasks_and_findings_show_in_note(self):
        self.task.plan(["find it", "fix it"])
        self.assertIn("[NOW] find it", self.task.note())
        self.assertIn("[TODO] fix it", self.task.note())
        self.task.finish("bug is in a.py")
        self.assertIn("[DONE] find it -> bug is in a.py", self.task.note())
        self.assertIn("[NOW] fix it", self.task.note())

    def test_finished_task_steps_become_one_line(self):
        self.task.plan(["find it", "fix it"])
        messages = self.base + step("read_file", 1)
        self.task.finish("bug is in a.py")
        messages += step("finish_task", 2) + step("read_file", 3)
        out = self.task.trim(messages)
        self.assertEqual(out[0], self.base[0])
        self.assertIn("Fix the bug please", out[1]["content"])
        self.assertIn("bug is in a.py", out[1]["content"])
        self.assertIn("- read_file : ok", out[1]["content"])
        self.assertEqual(out[2:], step("finish_task", 2) + step("read_file", 3))

    def test_building_does_not_change_the_history(self):
        self.task.plan(["find it"])
        messages = self.base + step("read_file", 1)
        once = self.task.trim(messages)
        self.assertEqual(self.task.trim(once), once)
        self.assertEqual(once[2:], step("read_file", 1))
        self.assertEqual(self.base[1]["content"], "Fix the bug please")   # input not changed

    def test_note_before_start(self):
        # Re-create to test the uninitialized state
        t = LongTask(str(Path(tempfile.mkdtemp()) / "m.db"))
        self.assertIn("(none yet)", t.note())
        self.assertTrue(t.needs_goal())

    def test_needs_goal_before_and_after_start(self):
        t = LongTask(str(Path(tempfile.mkdtemp()) / "m.db"))
        self.assertTrue(t.needs_goal())
        t.start("Test goal")
        # After start with no tasks, needs_goal should be False
        self.assertFalse(t.needs_goal())
        # After all tasks done, needs_goal should be True
        t.plan(["task1", "task2"])
        self.assertFalse(t.needs_goal())
        t.finish("done task1")
        self.assertFalse(t.needs_goal())
        t.finish("done task2")
        self.assertTrue(t.needs_goal())


if __name__ == "__main__":
    unittest.main()
