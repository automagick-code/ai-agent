"""The help (his word 12-30 21:10): real pages, files that exist, settings that are always right, and a tick that goes when a file changes."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import help_pages, options
from tools import help_check

ROOT = Path(__file__).resolve().parents[1]


class Help(unittest.TestCase):
    def test_pages_name_real_files_and_real_places(self):
        pages, names = help_pages.pages(ROOT), help_check.wanted()
        self.assertGreater(len(names), 18)
        self.assertEqual([p["id"] for p in pages[:3]], list(help_pages.ORDER))
        for p in pages:
            self.assertTrue(p["files"], p["id"])
            for f in p["files"]:
                self.assertTrue((ROOT / f).is_file(), f"{p['id']}: {f}")
            self.assertTrue(p["opens"] in ("", "chat", *names), p["opens"])
            self.assertTrue(p["text"].startswith("# "), p["id"])
            self.assertNotIn("\u2014", p["text"])

    def test_every_page_was_checked_once(self):
        self.assertEqual(help_check.state()["new"], [])      # a page nobody compared with the program is no help

    def test_all_settings_are_there_and_no_key_is_shown(self):
        rows = help_pages.settings({"agent": {"keep.mine": 30, "web.tavily": "tvly-secret", "browser.tabs": "keep"}})
        of = {r["label"]: r for r in rows}
        self.assertGreater(len(rows), 170)
        self.assertEqual((of["Files it made count as its own for"]["now"], of["Files it made count as its own for"]["changed"]), ("30 days", True))
        self.assertEqual((of["Its tabs when a job is done"]["usual"], of["Its tabs when a job is done"]["now"]), ("Close them", "Leave them open"))
        self.assertNotIn("tvly-secret", str(rows))
        self.assertTrue(all(r["now"] == r["usual"] for r in help_pages.settings({}) if not r["changed"]))

    def test_the_tick_goes_when_a_file_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "help").mkdir()
            (root / "static" / "js").mkdir(parents=True)
            shutil.copy(ROOT / "static" / "js" / "nav.js", root / "static" / "js")
            (root / "a.py").write_text("one")
            (root / "help" / "x.md").write_text("<!--\npage: X\nopens: Permissions\nfiles: a.py\n-->\n# X\n")
            before = help_pages.mark(root, help_pages.pages(root)[0])
            with mock.patch.object(help_check, "kept", lambda: {"x": ("0.1.0", before)}):
                self.assertEqual(help_check.state(root)["again"], [])
                (root / "a.py").write_text("two")
                self.assertEqual(help_check.state(root)["again"], ["x"])
                self.assertNotIn("Permissions", help_check.state(root)["missing"])


if __name__ == "__main__":
    unittest.main()
