"""Test core.runlog: events pass through, file is clipped."""
import sys
import tempfile
import unittest
from pathlib import Path

from core import runlog


class RunlogTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = Path(self.tmp.name).resolve()
        self.base = top / "app"
        self.base.mkdir()
        # docs/ must NOT exist — record() should do nothing
        self.events = [
            {"type": "content", "text": "hello"},
            {"type": "tool", "name": "write_file", "detail": "a.txt", "ok": True, "result": "ok"},
            {"type": "finish", "reason": "stop"},
            {"type": "usage", "tokens": 10},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def test_events_pass_through_no_docs_dir(self):
        """Without docs/ the generator yields every event and writes nothing."""
        collected = list(runlog.record(self.base, [{"role": "user", "content": "hi"}], self.events))
        self.assertEqual(collected, self.events)
        docs = self.base.parent / "docs"
        self.assertFalse(docs.exists())

    def test_events_pass_through_with_docs_dir(self):
        """With docs/ present, file is written after iteration."""
        docs = self.base.parent / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        md = docs / "last-run.md"
        self.assertFalse(md.exists())

        collected = list(runlog.record(self.base, [{"role": "user", "content": "say hi"}], self.events))
        self.assertEqual(collected, self.events)
        self.assertTrue(md.exists())
        text = md.read_text()
        self.assertIn("say hi", text)
        self.assertIn("write_file", text)
        self.assertIn("finish: stop", text)

    def test_max_200_lines(self):
        """Writing many sessions keeps only the newest 200 lines."""
        docs = self.base.parent / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        # Fill with >200 lines
        md = docs / "last-run.md"
        old_lines = [f"old line {i}" for i in range(250)]
        md.write_text("\n".join(old_lines))

        events = [{"type": "content", "text": "new"}]
        list(runlog.record(self.base, [{"role": "user", "content": "new msg"}], events))

        all_lines = md.read_text().splitlines()
        self.assertLessEqual(len(all_lines), 200)

    def test_300_char_cut(self):
        """Each item is cut to 300 characters."""
        docs = self.base.parent / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        long_text = "x" * 500
        events = [{"type": "content", "text": long_text}]
        list(runlog.record(self.base, [{"role": "user", "content": long_text}], events))

        md = docs / "last-run.md"
        text = md.read_text()
        # Every line should be ≤300 chars (excluding the separator line)
        for line in text.splitlines():
            if line.startswith("## "):
                continue
            self.assertLessEqual(len(line), 300, f"Line too long: {len(line)}")

    def test_logging_failure_does_not_break_chat(self):
        """If writing the file fails, events still pass through."""
        docs = self.base / "docs"
        docs.mkdir()
        md = docs / "last-run.md"
        md.touch()

        # Make it read-only so writing fails
        import os, stat
        old = md.stat().st_mode
        try:
            md.chmod(old & ~stat.S_IWRITE)
            collected = list(runlog.record(self.base, [{"role": "user", "content": "hi"}], self.events))
            self.assertEqual(collected, self.events)
        finally:
            md.chmod(old)


if __name__ == "__main__":
    unittest.main()
