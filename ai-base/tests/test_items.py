import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, goals, items, lessons, memo
from core.app import App
from web import api_agent
from agent_memory import db, memory


class ItemTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def number(self, reply):
        return int(reply.split("#")[1].rstrip("."))

    def test_update_keeps_the_number_and_the_old_wording(self):
        n = self.number(items.apply(self.base, {"op": "add", "type": "fact", "text": "db is in a.py"}))
        items.apply(self.base, {"op": "update", "id": n, "text": "db is in b.py " + "x" * 2000})
        self.assertTrue(memory.memory_get(n)["value"].startswith("db is in b.py"))
        self.assertEqual(memo.old(self.base)[0]["value"], "db is in a.py")
        items.apply(self.base, {"op": "drop", "id": f"#{n}"})
        with self.assertRaises(ValueError):
            items.apply(self.base, {"op": "update", "id": n, "text": "y"})

    def test_notes_follow_the_task_tree(self):
        job = goals.open_for(self.base, "c")
        job.request = "one then two"
        job.start(job.request)
        job.plan(["one", "two"])
        job.split(["inner"])
        items.apply(self.base, {"text": "only for inner", "keep": "task"}, job.goal_id)
        items.apply(self.base, {"text": "for one too", "keep": "parent"}, job.goal_id)
        items.apply(self.base, {"text": "for everything", "keep": "goal"}, job.goal_id)
        self.assertEqual(len(items.branch(job.goal_id)), 3)
        job.finish("done")
        self.assertEqual([x.split("] ")[1] for x in items.branch(job.goal_id)], ["for one too", "for everything"])
        job.finish("done")
        self.assertEqual([x.split("] ")[1] for x in items.branch(job.goal_id)], ["for everything"])

    def test_old_database_gains_columns_without_losing_rows(self):
        path = self.base / "config" / "memory.db"
        path.parent.mkdir(parents=True)
        db.set_path(str(path))
        db.init_schema()
        with db.conn() as c:
            c.execute("ALTER TABLE memories DROP COLUMN keywords")
            c.execute("INSERT INTO memories (value) VALUES ('old row')")
        db.init_schema()
        with db.conn() as c:
            self.assertEqual(c.execute("SELECT value, keywords FROM memories").fetchone()["value"], "old row")

    def test_real_app_path_saves_and_shows_the_note_with_its_number(self):
        app = App(self.base)
        app.settings.update(long_task=True, agent={"plan.on": False})
        sent = []
        script = [("make_tasks", {"tasks": ["read", "report"]}),
                  ("memory", {"op": "add", "type": "note", "text": "START says one step at a time"})]

        def fake(port, body, calls):
            sent.append(json.dumps(body["messages"]))
            if len(sent) <= len(script):
                name, args = script[len(sent) - 1]
                calls[0] = {"id": str(len(sent)), "name": name, "arguments": json.dumps(args)}
            else:
                yield {"type": "content", "text": "ok"}

        with mock.patch.object(agent_loop, "_turn", fake):
            list(api_agent.run(app, 1, [{"role": "user", "content": "read then report"}], None, "c"))
        self.assertRegex(sent[2], r"Your notes for this task:\\n#\d+ \[note\] START says")

    def test_preferences_show_their_number(self):
        items.apply(self.base, {"type": "preference", "text": "short answers"})
        self.assertRegex(lessons.note(self.base, "x"), r"#\d+ short answers")
