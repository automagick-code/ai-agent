"""The trail in the real chat (core/trail_chat.py): his words without the app's notes, "hello" is no job, a side question without an answer does not end the work."""
import tempfile
import unittest
from pathlib import Path

from core import promptbuild, steer
from core.trail_chat import Fit

NOTE = f"\n{promptbuild.MARK} {promptbuild.APP} Now: Thursday 2026-12-24, 15:20 (this PC's clock)."
WISH = {"wishes": [{"words": "a timer", "short": "a timer", "done_when": "it counts"}]}


def talk(text):
    return [{"role": "system", "content": "sys"}, {"role": "user", "content": text}]


class Chat(unittest.TestCase):
    def fit(self, answer):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.asked = []

        def ask(question, shape, system=""):
            self.asked.append(question)
            return answer(question, shape)
        return Fit(Path(tmp.name), "c", ask, 32000)

    def test_only_his_words(self):
        fit = self.fit(lambda q, s: WISH)
        fit(talk("make a timer" + NOTE), [])
        self.assertEqual(fit.t.said, ["make a timer"])
        self.assertNotIn("clock", self.asked[0])
        self.assertEqual(Fit.his(steer.PREFIX + "and sorted"), "and sorted")

    def test_hello_and_a_question_are_no_job(self):
        for text in ("hello, nice to see you", "What does main.py do?"):
            fit = self.fit(lambda q, s: {"wishes": []})
            sent = fit(talk(text + NOTE), [])
            self.assertEqual(fit.t.items, [])
            self.assertNotIn("What the user wants", sent[-1]["content"])
            self.assertEqual(fit.ending("Hello!"), ("", ""))

    def test_work_that_ends_with_a_question_is_a_job(self):
        fit = self.fit(lambda q, s: WISH)
        fit(talk("I need a timer. Is that hard?" + NOTE), [])
        self.assertEqual([i["what"] for i in fit.t.items], ["a timer"])

    def test_no_answer_to_a_side_question(self):
        def broken(q, s):
            raise ValueError("it wrote the same again and again")
        fit = self.fit(broken)
        messages = talk("make a timer" + NOTE)
        self.assertIn("1. [open] make a timer", fit(messages, [])[-1]["content"])
        for n in range(3):
            messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": f"a{n}", "type": "function", "function": {"name": "run_command", "arguments": '{"command": "python timer.py"}'}}]},
                         {"role": "tool", "tool_call_id": f"a{n}", "content": "[run_command: FAILED]\nNameError: x"}]
            sent = fit(messages, [])
        self.assertEqual(sent[-1]["role"], "tool")
        fit.ending("done")
        self.assertTrue(any("got no answer" in e["what"] for e in fit.t.events))

    def test_full_and_no_answer_still_clips(self):
        def broken(q, s):
            raise ValueError("x")
        fit = self.fit(broken)
        messages = talk("make a timer")
        fit(messages, [])
        for n in range(14):
            messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": f"a{n}", "type": "function", "function": {"name": "run_command", "arguments": '{"command": "dir"}'}}]},
                         {"role": "tool", "tool_call_id": f"a{n}", "content": "WORKED\n" + "a line\n" * 900}]
            fit(messages, [])
        self.assertGreater(fit.t.clips, 0)
        self.assertLess(fit.said["after"], 32000 * 0.7)


if __name__ == "__main__":
    unittest.main()
