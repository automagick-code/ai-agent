import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, goals, lessons, memo


class TaskFlowTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def test_new_request_replaces_an_unfinished_list_but_continue_does_not(self):
        task = goals.open_for(self.base, "c")
        task.start("old job")
        task.plan(["a", "b", "c"])
        task.request = "continue"
        task.plan(["x"])
        self.assertEqual(task.title, "old job")
        task.request = "new job"
        task.plan(["x"])
        self.assertEqual((task.title, [t["title"] for t in task.state()["tasks"]]), ("new job", ["x"]))

    def test_model_is_reminded_of_open_tasks_at_most_twice(self):
        turns = []

        def fake(port, body, calls):
            turns.append(body["messages"][-1])
            if len(turns) == 1:
                calls[0] = {"id": "1", "name": "write_file", "arguments": "{}"}
            yield {"type": "content", "text": "done"}

        with mock.patch.object(agent_loop, "_turn", fake):
            list(agent_loop.run(1, [{"role": "user", "content": "go"}], [], lambda n, a: "ok", unfinished=lambda: "[check] open"))
        self.assertEqual(len(turns), 4)
        self.assertEqual([m["content"] for m in turns[2:]], ["[check] open"] * 2)

    def test_edit_pin_and_cleanup(self):
        lessons.add_note(self.base, "tabs")
        memo.add(self.base, "project_fact", "shed: cedar")
        lessons.edit(self.base, "findings", 0, "shed: pine")
        lessons.pin(self.base, "shed: pine", True)
        self.assertIn("shed: pine", lessons.note(self.base, "unrelated words"))
        for i in range(35):
            memo.add(self.base, "project_fact", f"finding number {i}")
        doomed = lessons.cleanup(self.base, False)
        self.assertEqual(len(doomed), 5)
        self.assertNotIn("shed: pine", doomed)
        lessons.cleanup(self.base, True)
        self.assertEqual(len(lessons.get(self.base)["findings"]), 31)

class WantsListTest(unittest.TestCase):
    def test_only_real_jobs_get_a_task_list(self):
        task = goals.open_for(Path(tempfile.mkdtemp()), "c")
        for text, wanted in (("Remember: always name test files test_something.", False),
                             ("copy the word banana to my clipboard", False),
                             ("Make one.txt, then two.txt, as two tasks.", True)):
            task.request = text
            self.assertEqual(task.wants_list(), wanted, text)
