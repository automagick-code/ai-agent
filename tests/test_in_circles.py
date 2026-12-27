"""Thinking in circles is broken off (core/in_circles.py)."""
import unittest
from unittest import mock

from core import agent_loop, in_circles, lastsent, usage


class Circles(unittest.TestCase):
    def test_counts_over_pieces_and_leaves_normal_thinking_alone(self):
        w = in_circles.Watch()
        for _ in range(9):
            self.assertFalse(any(w.feed(x) for x in ("Hmm. Let me recon", "sider this. ", "There are 84 rows. ")))
        self.assertTrue(w.feed("Wait, let me re-read the question."))
        w.new()
        self.assertFalse(any(w.feed("Let me read the next file. Then let me run it. ") for _ in range(200)))

    def run_it(self, always):
        sent = []

        def turn(port, body, calls):
            sent.append([dict(m) for m in body["messages"]])
            if len(sent) == 1 or always and len(sent) <= in_circles.TIMES + 1:
                for _ in range(30):
                    yield {"type": "reasoning", "text": "Actually, let me reconsider. "}
                if always and len(sent) <= in_circles.TIMES:
                    raise AssertionError("it was not broken off")
            yield {"type": "content", "text": "It was all four."}
        messages = [{"role": "user", "content": "who was it?"}]
        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000), mock.patch.object(lastsent, "save", lambda b: None):
            events = list(agent_loop.run(1, messages, [], lambda n, a: ""))
        return sent, events

    def test_it_is_told_and_goes_on(self):
        sent, events = self.run_it(False)
        self.assertEqual(len(sent), 2)
        self.assertTrue(sent[1][-1]["content"].startswith("[app note]"))
        self.assertIn("10 times", sent[1][-1]["content"])
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "content"), "It was all four.")

    def test_only_so_often(self):
        self.assertEqual(len(self.run_it(True)[0]), in_circles.TIMES + 1)


if __name__ == "__main__":
    unittest.main()
