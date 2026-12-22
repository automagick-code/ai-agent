"""A thought that goes round in circles is ended by the app; errors that hide their cause are said in plain words (12-21 task spend)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop
from core.workplan import hints


class Hurry(unittest.TestCase):
    def run_loop(self, think, turns):
        sent, turns = [], iter(turns)

        def turn(port, body, calls):
            sent.append(list(body["messages"]))
            for kind, text in next(turns):
                yield {"type": kind, "text": text}

        def fit(messages, specs):
            return messages
        fit.think = think
        with mock.patch.object(agent_loop, "_turn", turn):
            events = list(agent_loop.run(1, [{"role": "user", "content": "x"}], [], lambda n, a: "", fit=fit))
        return sent, "".join(e.get("text", "") for e in events if e["type"] == "content")

    def test_a_long_thought_is_ended_once(self):
        sent, said = self.run_loop(100, [[("reasoning", "hmm " * 20)] * 5 + [("content", "never said")], [("reasoning", "ok " * 50), ("content", "Done.")]])
        self.assertEqual(said, "Done.")
        self.assertIn("Stop weighing", sent[1][-1]["content"])
        self.assertIn("hmm hmm", sent[1][-1]["content"])

    def test_off_and_short_ones_are_left_alone(self):
        for think, words in ((0, "hmm " * 500), (100000, "hmm " * 50)):
            sent, said = self.run_loop(think, [[("reasoning", words), ("content", "Done.")]])
            self.assertEqual((len(sent), said), (1, "Done."))


class Hints(unittest.TestCase):
    def test_file_and_folder_of_one_name(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "spend").mkdir()
            self.assertEqual(hints.known("ModuleNotFoundError: No module named 'spend.cli'; 'spend' is not a package", d), "")
            (Path(d) / "spend.py").write_text("x = 1\n", encoding="utf-8")
            self.assertIn("same name", hints.known("ModuleNotFoundError: No module named 'spend.cli'; 'spend' is not a package", d))
            (Path(d) / "csv.py").write_text("x = 1\n", encoding="utf-8")
            self.assertIn("Rename your file", hints.known("AttributeError: module 'csv' has no attribute 'writer'", d))
            self.assertEqual(hints.known("AssertionError: 1 != 2", d), "")


if __name__ == "__main__":
    unittest.main()
