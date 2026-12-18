"""Closing a task, failing tools, finished subtasks, and the editor."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, closing, goals, items, lessons, memo
from core.app import App
from web import api_agent, api_edit
from agent_memory import db, memory


class StepTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.app = App(self.base)
        self.app.settings.update(long_task=True, agent={"plan.on": False})

    def run_app(self, script, request="read then report", answers=None):
        """The real app path with a scripted model. Returns (prompts sent, forced questions)."""
        sent, asked = [], []

        def fake(port, body, calls):
            sent.append(json.loads(json.dumps(body["messages"])))
            if len(sent) <= len(script) and script[len(sent) - 1]:
                name, args = script[len(sent) - 1]
                calls[0] = {"id": f"c{len(sent)}", "name": name, "arguments": json.dumps(args)}
            else:
                yield {"type": "content", "text": "ok"}

        def ask(question, shape):
            asked.append(question)
            return answers(question, shape) if answers else {}

        with mock.patch.object(agent_loop, "_turn", fake), mock.patch.object(closing, "asker", lambda port: ask):
            list(api_agent.run(self.app, 1, [{"role": "user", "content": request}], None, "c"))
        return sent, asked

    def values(self):
        with db.conn() as c:
            return [r[0] for r in c.execute("SELECT value FROM memories WHERE status='active'")]

    def test_closing_a_task_keeps_drops_and_adds(self):
        def answers(question, shape):
            if "Task just finished: read" not in question:
                return {}
            first, second = [int(x.split()[0]) for x in question.split("\n#")[1:3]]
            return {"old": [{"id": first, "keep": "project"}, {"id": second, "keep": "drop"}],
                    "new": [{"type": "fact", "text": "the plan is in START.md", "keywords": "plan",
                             "keep": "project", "replaces": 0}]}

        script = [("make_tasks", {"tasks": ["read", "report"]}),
                  ("memory", {"op": "add", "type": "note", "text": "useful note"}),
                  ("memory", {"op": "add", "type": "note", "text": "scratch note"}),
                  ("finish_task", {"finding": "read it"})]
        sent, _asked = self.run_app(script, request="read START.md then report", answers=answers)
        self.assertIn("useful note", self.values())
        self.assertIn("the plan is in START.md", self.values())
        self.assertNotIn("scratch note", self.values())
        self.assertIn("Memory: kept #", sent[4][-2]["content"])

    def test_a_failed_memory_question_does_not_stop_the_job(self):
        def answers(question, shape):
            raise ValueError("boom")

        script = [("make_tasks", {"tasks": ["read", "report"]}), ("finish_task", {"finding": "read it"})]
        self.app.settings.update(agent={"plan.on": False, "memory.after": 0})
        sent, _asked = self.run_app(script, answers=answers)
        self.assertIn("Memory question failed: boom", json.dumps(sent[2]))

    def test_second_failure_opens_a_fix_subtask(self):
        bad = ("run_command", {"command": "no-such-program-1"})
        script = [("make_tasks", {"tasks": ["read", "report"]}), bad, ("run_command", {"command": "no-such-program-2"}), None]
        sent, _asked = self.run_app(script)
        self.assertIn("has now failed twice", json.dumps(sent[3]))
        job = goals.open_for(self.base, "c")
        self.assertEqual([t["title"] for t in job.rows()], ["read", "fix: run_command", "report"])

    def test_a_finished_subtask_keeps_its_results_until_the_cut(self):
        (self.base / "big.txt").write_text("z" * 2000, encoding="utf-8")
        self.app.settings.update(folders=[str(self.base)])
        script = [("make_tasks", {"tasks": ["read", "report"]}), ("split_task", {"steps": ["open it"]}),
                  ("read_file", {"path": str(self.base / "big.txt")}), ("finish_task", {"finding": "z file"})]
        sent, _asked = self.run_app(script)
        self.assertIn("z" * 2000, json.dumps(sent[3]))
        self.assertIn("z" * 2000, json.dumps(sent[4]))         # far below 70%: nothing is removed

    def test_notes_are_asked_for_before_a_cut(self):
        job = goals.open_for(self.base, "c")
        job.start("big job")
        job.ask = lambda q, s: {"notes": [{"text": "line 40 has the bug", "source": "a.py", "keywords": "bug"}]}
        job.ctx = 2000
        messages = []
        for n in range(6):
            messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": str(n)}]},
                         {"role": "tool", "tool_call_id": str(n), "content": "y" * 3000}]
        closing.before_cut(job, messages, [])
        self.assertTrue(any("line 40" in x for x in items.branch(job.goal_id)))

    def test_old_command_dumps_are_archived_once(self):
        memo.add(self.base, "lesson", "`cp a b` failed (no). This worked: `copy a b`")
        memo.add(self.base, "lesson", "tests run from ai-base")
        lessons.ensure_notes(self.base, "p")
        self.assertEqual(lessons.get(self.base)["lessons"], ["tests run from ai-base"])

    def test_editor_changes_items_tasks_and_goals(self):
        def post(**body):
            return api_edit.edit_post(self.app, {"body": body})

        self.run_app([("make_tasks", {"tasks": ["read", "report"]}), ("split_task", {"steps": ["inner"]}),
                      ("memory", {"op": "add", "type": "note", "text": "the server port is 8080 today"})], answers=None)
        items.apply(self.base, {"type": "fact", "text": "The server port is 8080 today."})
        view = post()
        note = next(i for i in view["items"] if i["type"] == "note")
        self.assertEqual(note["like"], next(i["id"] for i in view["items"] if i["text"].startswith("The server")))   # the longer kept one
        self.assertTrue(note["sent"])
        view = post(item={"id": note["id"], "type": "fact", "keep": "always"})
        self.assertEqual(memory.memory_get(note["id"])["scope"], "global")
        goal = view["goals"][0]
        first = goal["tasks"][0]["id"]
        view = post(task={"id": first, "done": True})
        self.assertEqual([t["status"] for t in view["goals"][0]["tasks"]], ["done", "done", "active"])
        view = post(task={"id": first, "delete": True})
        self.assertEqual([t["title"] for t in view["goals"][0]["tasks"]], ["report"])
        self.assertEqual(post(goal={"id": goal["id"], "delete": True})["goals"], [])


if __name__ == "__main__":
    unittest.main()
