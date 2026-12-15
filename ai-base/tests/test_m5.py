"""M5 screens: the cut log, and one memory's full details and history."""
import tempfile
import unittest
from pathlib import Path

from core import cutlog, memo  # noqa: E402  (memo puts agent_memory on the path)
from agent_memory import db, memory  # noqa: E402
from web import api_edit


class App:
    def __init__(self, base):
        self.base = base


class CutLog(unittest.TestCase):
    def test_records_what_left(self):
        with tempfile.TemporaryDirectory() as d:
            before = [{"role": "system", "content": "s"}, {"role": "user", "content": "old"},
                      {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read_file"}}]},
                      {"role": "user", "content": "new"}]
            after = [before[0], before[3]]
            cutlog.record(Path(d), "chat1", before, after, 900, 200)
            cuts = cutlog.read(Path(d), "chat1")
            self.assertEqual(len(cuts), 1)
            self.assertEqual([m["role"] for m in cuts[0]["removed"]], ["user", "assistant"])
            self.assertIn("read_file", cuts[0]["removed"][1]["text"])
            self.assertEqual((cuts[0]["before"], cuts[0]["after"]), (900, 200))
            self.assertEqual(cutlog.read(Path(d), "other"), [])

    def test_keeps_last_twenty(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(25):
                cutlog.record(Path(d), "c", [{"role": "user", "content": str(i)}], [], i, 0)
            self.assertEqual(len(cutlog.read(Path(d), "c")), 20)


class Details(unittest.TestCase):
    def test_all_fields_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            app = App(Path(d))
            memo.add(app.base, "project_fact", "tests run from ai-base")
            with db.conn() as c:
                first = c.execute("SELECT id FROM memories ORDER BY id DESC").fetchone()["id"]
            newer = memory.memory_write("project_fact", "k", "tests run from ai-base with -t .", scope="project",
                                        project_id=memo.bucket())
            newer = newer if isinstance(newer, int) else newer["id"]
            with db.conn() as c:
                c.execute("UPDATE memories SET supersedes=? WHERE id=?", (first, newer))
            memo.supersede(first)
            view = api_edit.edit_get(app, {"query": {}})
            self.assertIn(first, [i["id"] for i in view["old"]])
            got = api_edit.item_get(app, {"query": {"id": newer}})
            for field in ("value", "scope", "confidence", "source", "evidence", "created_at", "updated_at", "status",
                          "supersedes", "project_name", "pinned", "off"):
                self.assertIn(field, got["item"])
            self.assertEqual([v["id"] for v in got["history"]][0], first)


class NoteFixes(unittest.TestCase):
    def test_source_said_once(self):
        from core import items
        row = {"id": 30, "kind": "project_fact", "value": "keep it (user session prompt 2026-12-14)",
               "source": "user session prompt 2026-12-14", "confidence": 0.8, "expires_at": None}
        self.assertEqual(items.line(row).count("user session prompt"), 1)
        row["value"] = "keep it"
        self.assertEqual(items.line(row).count("user session prompt"), 1)

    def test_chat_requests_use_one_slot(self):
        src = (Path(__file__).parents[1] / "core" / "agent_loop.py").read_text(encoding="utf-8")
        self.assertIn('"id_slot": 0', src)
        src = (Path(__file__).parents[1] / "core" / "promptbuild.py").read_text(encoding="utf-8")
        self.assertIn("The whole chat so far", src)
