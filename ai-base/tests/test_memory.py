import json
import tempfile
import unittest
from pathlib import Path

from core import agent_loop, goals, lessons, longmode, memo


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def test_old_json_notes_move_once_and_reason_is_kept(self):
        (self.base / "config").mkdir()
        (self.base / "config" / "agent_state.json").write_text(json.dumps({"notes": ["old note"], "lessons": []}))
        lessons.add_note(self.base, "never force push", "it lost work")
        self.assertEqual(lessons.get(self.base)["notes"], ["old note", "never force push (why: it lost work)"])

    def test_lessons_are_recalled_only_for_a_matching_job(self):
        memo.add(self.base, "lesson", "`python unittest discover` failed. This worked: `python -m unittest`")
        self.assertIn("unittest", lessons.note(self.base, "run the unittest discover step"))
        self.assertNotIn("unittest", lessons.note(self.base, "paint the kitchen wall"))

    def test_fifty_steps_still_state_the_goal_and_where_we_were(self):
        task = goals.open_for(self.base, "c")
        task.start("Build the garden shed")
        specs, execute, fit = longmode.wrap(task, [], lambda n, a: "x" * 500, lambda m, s: m)
        execute("make_tasks", {"tasks": ["cut wood", "paint"]})
        messages = [{"role": "user", "content": "Build the garden shed"}]
        for i in range(50):
            call = {"id": str(i), "type": "function", "function": {"name": "write_file", "arguments": "{}"}}
            messages += [{"role": "assistant", "content": "", "tool_calls": [call]},
                         {"role": "tool", "tool_call_id": str(i), "content": execute("write_file", {"path": f"a{i}.txt"})}]
        sent = json.dumps(fit(messages, specs))
        self.assertIn("Build the garden shed", sent)
        self.assertIn("WHERE I LEFT OFF", sent)
        self.assertIn("a49.txt", sent)

    def test_finding_is_recalled_in_a_later_goal(self):
        first = goals.open_for(self.base, "a")
        first.start("Fix the printer driver")
        first.plan(["find printer driver"])
        first.finish("printer driver lives in D:/drivers")
        later = goals.open_for(self.base, "b")
        later.start("Update the printer driver")
        self.assertIn("D:/drivers", later.note())

    def test_finishing_next_to_another_tool_leaves_no_stray_result(self):
        task = goals.open_for(self.base, "c")
        task.start("two things")
        calls = [{"id": i, "type": "function", "function": {"name": n, "arguments": "{}"}}
                 for i, n in (("1", "write_file"), ("2", "finish_task"))]
        messages = [{"role": "user", "content": "go"}, {"role": "assistant", "content": "", "tool_calls": calls},
                    {"role": "tool", "tool_call_id": "1", "content": "ok"}, {"role": "tool", "tool_call_id": "2", "content": "ok"}]
        self.assertEqual([m["role"] for m in task.trim(messages)], ["user"])
