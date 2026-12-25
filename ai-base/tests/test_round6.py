"""Undo after create and delete, of one file, and what is not reported (2026-12-16)."""
import tempfile
import unittest
from pathlib import Path

from core import steer, transcript, undo

from . import test_tools3


class Undo(test_tools3.Base):
    def test_create_delete_undo_brings_it_back(self):
        self.do("write_file", path="junk.txt", content="junk")
        self.do("delete", path="junk.txt")
        out = self.do("undo", op="back")
        self.assertIn("junk.txt is there again", out)
        self.assertEqual((self.root / "junk.txt").read_text(), "junk")
        self.assertIn("is gone again", self.do("undo", op="back"))               # one more step: before it was made
        self.assertFalse((self.root / "junk.txt").exists())
        with self.assertRaises(ValueError) as seen:
            self.do("undo", op="back")
        self.assertIn("nothing left", str(seen.exception))

    def test_only_this_file(self):
        self.put("a.txt", "a")
        self.put("b.txt", "b")
        self.do("delete", path="a.txt")
        self.do("delete", path="b.txt")
        self.do("write_file", path="c.txt", content="c")
        self.assertIn("delete a.txt", self.do("undo", op="list"))
        self.do("undo", op="back", path="a.txt")
        self.assertEqual([(self.root / f).exists() for f in ("a.txt", "b.txt", "c.txt")], [True, False, True])
        event = self.changes.event()["id"]                                        # the user's Undo still takes all of it back
        self.assertEqual(undo.switch(self.base, "c", event)["left"], [])
        self.assertEqual([(self.root / f).exists() for f in ("a.txt", "b.txt", "c.txt")], [True, True, False])


@unittest.skipIf(test_tools3.os.name == "nt", "these commands are written for Linux")
class Noise(test_tools3.Base):
    def test_downloads_and_logs_are_not_reported(self):
        self.put("x.log", "1")
        self.put("m.gguf.incomplete", "1")
        out = self.do("run_command", command="echo 2 >> x.log; echo 2 >> m.gguf.incomplete; echo 2 > y.txt")
        self.assertIn("created 1 (y.txt), changed 0", out)
        self.assertIn("deleted 1 (x.log)", self.do("run_command", command="rm x.log"))
        self.do("undo", op="back")
        self.assertTrue((self.root / "x.log").exists())


class Stopping(unittest.TestCase):
    def test_stop_is_stop(self):
        for text, yes in (("stop", True), ("ok stop please", True), ("Stop it now.", True), ("wait, hold on", True), ("the stop button is broken", False), ("also add a test", False)):
            box = steer.open_for("s")
            steer.add("s", text)
            box.take()
            self.assertEqual(box.stopped, yes, text)
            steer.close("s", box)

    def test_a_note_sent_in_between_does_not_lose_the_history(self):
        with tempfile.TemporaryDirectory() as folder:
            user = lambda t: {"role": "user", "content": t}
            transcript.save(Path(folder), "c", "S", [user("do it"), user(steer.PREFIX + "and be quick"), {"role": "assistant", "content": "ok"}])
            self.assertIsNotNone(transcript.load(Path(folder), "c", [user("do it"), user("and be quick"), {"role": "assistant", "content": "ok"}, user("next")]))


if __name__ == "__main__":
    unittest.main()
