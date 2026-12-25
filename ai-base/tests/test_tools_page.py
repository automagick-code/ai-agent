"""The Tools page opens without searching the folders; the list of important files comes only when it is asked for."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import important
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
