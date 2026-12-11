"""Bugs found in review: each test fails on the old code."""
from agent_memory import context, continuation, memory, tasks
from agent_memory.loop import run_agent
from agent_memory.tools import Ctx, dispatch
from .base import DBTestCase


class ReviewTests(DBTestCase):
    def setUp(self):
        super().setUp()
        self.p = tasks.create_project("P")
        old = tasks.create_goal(self.p, "Old goal")
        self.other = [tasks.add_task(old, "unrelated A"), tasks.add_task(old, "unrelated B")]
        self.g = tasks.create_goal(self.p, "Fix the crash")     # goal id differs from its task ids
        self.t = tasks.add_task(self.g, "Find the bug")

    def text(self, task=None):
        return context.build_context(self.p, self.g, task)["text"]

    def test_active_task_is_shown(self):
        self.assertIn("Title: Find the bug", self.text(self.t))

    def test_goal_survives_without_a_task(self):
        self.assertTrue(dispatch("save_progress", {"objective": "look at logs"}, Ctx(self.p, self.g, None))["ok"])
        self.assertIn("Goal: Fix the crash", self.text())
        self.assertIn("look at logs", self.text(self.t))
        self.assertIsNone(continuation.continuation_latest(self.other[1]))

    def test_newest_note_wins(self):
        for note in ("first", "second"):
            continuation.continuation_write(self.t, note)
        self.assertEqual(continuation.continuation_latest(self.t)["objective"], "second")

    def test_other_tasks_notes_stay_out(self):
        memory.memory_write("lesson", "k", "private", scope="task", project_id=self.p, task_id=self.other[0])
        self.assertNotIn("private", self.text(self.t))

    def test_app_tools_run_and_results_are_kept(self):
        seen = []

        def model(messages, tools=None):
            seen.append(messages)
            if len(seen) > 2:
                return {"content": "ok"}
            return {"content": "", "tool_calls": [{"function": {"name": "read_file", "arguments": "{}"}}]}

        run_agent(Ctx(self.p, self.g, self.t), "read", model, run_tool=lambda n, a: f"CONTENTS {len(seen)}")
        self.assertIn("CONTENTS 1", str(seen[2]))
        self.assertIn("CONTENTS 2", str(seen[2]))
