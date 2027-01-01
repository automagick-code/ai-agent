"""The Tools page opens without searching the folders; the list of important files comes only when it is asked for."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import cards, important, options
from web import api_tools


class Page(unittest.TestCase):
    def test_important_files_are_looked_for_only_when_asked(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "app"
            (base / "config").mkdir(parents=True)
            (Path(d) / "work").mkdir()
            (Path(d) / "work" / "a.db").write_bytes(b"x")
            now = {"folders": [str(Path(d) / "work")]}
            app = SimpleNamespace(base=base, settings=SimpleNamespace(load=lambda: now, change=lambda f: now.update(f(now))))
            important.forget()
            with mock.patch.object(important, "table", side_effect=AssertionError("searched")):
                self.assertTrue(api_tools.page(app, {})["tools"])
                self.assertTrue(api_tools.save(app, {"body": {"set": {"run.seconds": 60}}})["tools"])
            self.assertIn("a.db", str(api_tools.important_get(app, {})))

    def test_it_reads_the_database_a_few_times_whatever_is_in_it(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            base = Path(d) / "app"
            (base / "config").mkdir(parents=True)
            now = {"folders": [d]}
            app = SimpleNamespace(base=base, settings=SimpleNamespace(load=lambda: now))
            api_tools.page(app, {})
            for n in range(40):
                cards.save(f"tool{n}", "program", {"known": {"about": "x", "version": "1"}, "fixes": [{"find": "--a", "put": "--b"}]}, "", "", None, None, "kept")
                cards.note_call(f"tool{n}", {}, n % 2 == 0, "no", None, "c")
            real, opened = cards.db.conn, []
            with mock.patch.object(cards.db, "conn", side_effect=lambda: opened.append(1) or real()):
                data = api_tools.page(app, {})
            self.assertLessEqual(len(opened), 4)
            self.assertEqual((len(data["programs"]), len(data["learned"])), (40, 40))

    def test_every_setting_has_a_text(self):
        for _id, _title, items in options.GROUPS:
            for s in items:
                self.assertTrue(s["label"] and (s["help"] or s.get("old") or _id in ("plan", "memory", "important")), s["id"])
        gone = {"run.output", "plan.pick", "web.deep_rounds", "learn.after", "sheet.make", "answers.label"} & set(options.SETTINGS)
        self.assertEqual(gone, set())
        self.assertEqual(options.Options({"agent": {"run.output": 5, "learn.fix": "no", "do.install": "ask"}})("do.install"), "ask")      # old saved ones do no harm
