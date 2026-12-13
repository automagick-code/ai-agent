import tempfile
import unittest
from pathlib import Path

from core import goals, lessons, longmode, memo, tasktree


class TreeAndMemoryTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def job(self, *titles):
        job = goals.open_for(self.base, "c")
        job.request = "do one then two"
        job.start(job.request)
        job.plan(list(titles))
        return job

    def marks(self, job):
        return {t["num"]: t["status"] for t in job.rows()}

    def test_several_finished_tasks_are_closed_at_once(self):
        job = self.job("one", "two", "three")
        job.finish("all of it", ["2", "3."])
        self.assertEqual(set(self.marks(job).values()), {"done"})
        self.assertEqual(job.unfinished(), "")

    def test_reminder_says_it_is_not_the_user(self):
        text = self.job("one", "two").unfinished()
        self.assertTrue(text.startswith("[check]"))
        self.assertIn("NOT the user", text)
        self.assertIn("2. two", text)

    def test_side_problem_returns_to_its_parent(self):
        job = self.job("build", "ship")
        job.split(["fix the bug"])
        job.split(["read the log"])
        self.assertEqual(self.marks(job), {"1": "created", "1.1": "created", "1.1.1": "active", "2": "created"})
        job.finish("read it")
        self.assertEqual(self.marks(job)["1.1"], "active")
        job.finish("fixed")
        self.assertEqual(self.marks(job)["1"], "active")
        job.finish("built")
        self.assertEqual(self.marks(job)["2"], "active")
        self.assertEqual(tasktree.goals()[0]["open"], 1)

    def test_learned_is_kept_as_a_lesson(self):
        job = self.job("one", "two")
        _specs, run, _fit = longmode.wrap(job, [], lambda n, a: "", lambda m, s: m)
        run("finish_task", {"finding": "ok", "learned": "tests live in ai-base/tests"})
        self.assertIn("tests live in ai-base/tests", lessons.get(self.base)["lessons"])

    def test_categories_tool_facts_and_replacing(self):
        lessons.remember(self.base, {"text": "I like short answers", "kind": "preference"})
        lessons.remember(self.base, {"text": "timeout does not work here", "kind": "tool", "tool": "run_command"})
        specs = [{"type": "function", "function": {"name": n, "description": "d"}} for n in ("run_command", "read_file")]
        out = lessons.with_tool_facts(self.base, specs)
        self.assertIn("timeout does not work", out[0]["function"]["description"])
        self.assertEqual(out[1]["function"]["description"], "d")
        self.assertIn("short answers", lessons.note(self.base, "anything"))
        self.assertNotIn("timeout", lessons.note(self.base, "timeout"))
        lessons.remember(self.base, {"text": "I like long answers", "kind": "preference", "replaces": "short answers"})
        self.assertEqual(lessons.get(self.base)["preferences"], ["I like long answers"])
        gone = memo.old(self.base)[0]
        self.assertEqual(gone["status"], "superseded")
        memo.restore(gone["id"])
        self.assertEqual(len(lessons.get(self.base)["preferences"]), 2)
