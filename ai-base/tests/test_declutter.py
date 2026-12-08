import tempfile
import unittest
from pathlib import Path

from tools import declutter


class DeclutterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        for d in ("Models", ".git", "ai-base", "runtime", "old_tests", "python3152"):
            (self.root / d).mkdir()
        (self.root / "python3152" / "python.exe").write_text("x")
        (self.root / "Models" / "big.gguf").write_text("model")
        (self.root / "old_tests" / "t.py").write_text("junk")
        (self.root / "gui.py").write_text("junk")
        (self.root / "notes.txt").write_text("junk")

    def tearDown(self):
        self.tmp.cleanup()

    def names(self, items):
        return sorted(p.name for p in items)

    def test_plan_keeps_protected_and_python_homes(self):
        kept, moved = declutter.plan(self.root, declutter.DEFAULT_KEEP)
        self.assertEqual(self.names(moved), ["gui.py", "notes.txt", "old_tests"])
        self.assertIn("python3152", self.names(kept))
        self.assertIn("Models", self.names(kept))

    def test_extra_keep(self):
        _, moved = declutter.plan(self.root, declutter.DEFAULT_KEEP | {"notes.txt"})
        self.assertNotIn("notes.txt", self.names(moved))

    def test_preview_changes_nothing_and_apply_moves_then_undo_restores(self):
        _, moved = declutter.plan(self.root, declutter.DEFAULT_KEEP)
        self.assertTrue((self.root / "gui.py").exists())  # planning moved nothing
        archive = declutter.apply(self.root, moved)
        self.assertFalse((self.root / "gui.py").exists())
        self.assertTrue((archive / "gui.py").exists())
        self.assertTrue((archive / "old_tests" / "t.py").exists())
        self.assertTrue((self.root / "Models" / "big.gguf").exists())
        (self.root / "notes.txt").write_text("a newer file")  # must not be overwritten by undo
        skipped = declutter.undo(self.root, archive)
        self.assertEqual(skipped, ["notes.txt"])
        self.assertTrue((self.root / "gui.py").exists())
        self.assertEqual((self.root / "notes.txt").read_text(), "a newer file")


if __name__ == "__main__":
    unittest.main()
