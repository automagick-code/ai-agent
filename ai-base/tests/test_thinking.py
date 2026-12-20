"""The model's thinking is saved per chat, numbered by turn so it lines up with the transcript."""
import tempfile
import unittest
from pathlib import Path

from core import thinking, transcript


class Thinking(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def test_blocks_are_saved_by_turn(self):
        messages = [{"role": "user", "content": "hi"}]
        rec = thinking.Recorder(self.base, "c1", messages)
        for ev in ({"type": "reasoning", "text": "I should "}, {"type": "reasoning", "text": "read the file."}, {"type": "tool", "name": "read_file"}):
            rec.feed(ev)
        messages.append({"role": "assistant", "content": "", "tool_calls": []})
        rec.feed({"type": "reasoning", "text": "Now answer."})
        rec.flush()
        self.assertEqual(thinking.read(self.base, "c1"), {1: "I should read the file.", 2: "Now answer."})

    def test_nothing_without_thinking_and_forget(self):
        rec = thinking.Recorder(self.base, "c2", [])
        rec.feed({"type": "content", "text": "hello"})
        rec.flush()
        self.assertEqual(thinking.read(self.base, "c2"), {})
        rec.feed({"type": "reasoning", "text": "x"})
        rec.flush()
        transcript.forget(self.base, "c2")
        self.assertEqual(thinking.read(self.base, "c2"), {})


if __name__ == "__main__":
    unittest.main()
