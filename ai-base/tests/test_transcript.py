"""The full history is kept between replies, and cut only at the cut point, once."""
import json
import unittest

from core import context_budget, longmode, transcript
from tests.test_memory_m2 import Base


def user(t):
    return {"role": "user", "content": t}


def step(n, size):
    return [{"role": "assistant", "content": "", "tool_calls": [
        {"id": str(n), "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": f"c{n}"})}}]},
        {"role": "tool", "tool_call_id": str(n), "content": f"OUT{n} " + "x" * size}]


class Transcript(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.base = Path(tempfile.mkdtemp())

    def test_history_with_tool_steps_comes_back_for_the_next_message(self):
        history = [user("read a.py")] + step(1, 50) + [{"role": "assistant", "content": "done"}]
        transcript.save(self.base, "chat1", "SYS", history)
        browser = [user("read a.py"), {"role": "assistant", "content": "done"}, user("now b.py")]
        system, got = transcript.load(self.base, "chat1", browser)
        self.assertEqual((system, got), ("SYS", history))

    def test_a_different_chat_or_an_edited_message_is_not_matched(self):
        transcript.save(self.base, "chat1", "SYS", [user("read a.py")])
        self.assertIsNone(transcript.load(self.base, "chat1", [user("something else"), user("next")]))
        self.assertIsNone(transcript.load(self.base, "other", [user("read a.py"), user("next")]))

    def test_still_matched_after_a_cut_removed_early_messages(self):
        saved = [user("first"), user("[Notes on the older part of this conversation]"), user("third")]
        transcript.save(self.base, "c", "", saved)
        browser = [user("first"), user("second"), user("third"), user("fourth")]
        self.assertIsNotNone(transcript.load(self.base, "c", browser))


class CutPoint(Base):
    def wrapped(self, ctx):
        job = self.job()
        job.ctx, job.cut_at = ctx, 0.70
        fit = lambda m, s: context_budget.fit(m, s, ctx, 0.70, keep_first=True, keep=0.15)
        return longmode.wrap(job, [], lambda n, a: "", fit)[2]

    def test_nothing_is_removed_below_the_cut_point(self):
        fit = self.wrapped(100000)
        messages = [{"role": "system", "content": "s"}, user("work")] + [m for n in range(5) for m in step(n, 3000)]
        before = json.dumps(messages)
        sent = fit(messages, [])
        self.assertEqual(json.dumps(messages), before)
        self.assertIn("OUT0 " + "x" * 3000, json.dumps(sent))

    def test_one_cut_then_the_start_of_the_prompt_stays_the_same(self):
        fit = self.wrapped(20000)
        messages = [{"role": "system", "content": "s"}, user("work")] + [m for n in range(30) for m in step(n, 2000)]
        first = fit(messages, [])
        size = context_budget.estimate(messages, [])
        self.assertLess(size, 20000 * 0.20)                    # cut down to about 15%, kept in the history itself
        messages += step(99, 100)
        second = fit(messages, [])
        start = json.dumps(first[:-1])                       # all but the note at the end
        self.assertTrue(json.dumps(second).startswith(start[:-1]))   # same start: the cache is reused


if __name__ == "__main__":
    unittest.main()


class TwoReplies(unittest.TestCase):
    def test_the_second_message_still_has_the_first_replys_tool_steps(self, advanced=False):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from core import agent_loop, usage
        from core.app import App
        from web import api_agent
        base = Path(tempfile.mkdtemp())
        app = App(base)
        (base / "a.txt").write_text("SECRET-CONTENT " * 20, encoding="utf-8")
        app.settings.update(folders=[str(base)], long_task=advanced, agent={"plan.on": False})
        sent = []

        def turn(port, body, calls):
            sent.append(json.dumps(body["messages"]))
            if len(sent) == 1:
                calls[0] = {"id": "1", "name": "read_file", "arguments": json.dumps({"path": str(base / "a.txt")})}
            else:
                yield {"type": "content", "text": "answer"}

        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000):
            list(api_agent.run(app, 1, [user("read a.txt")], None, "chatX"))
            reply = [user("read a.txt"), {"role": "assistant", "content": "answer"}, user("what was in it?")]
            list(api_agent.run(app, 1, reply, None, "chatX"))
        self.assertIn("SECRET-CONTENT", sent[-1])
        self.assertEqual(json.loads(sent[0])[0], json.loads(sent[-1])[0])     # same start of the prompt

    def test_same_in_advanced_mode(self):
        self.test_the_second_message_still_has_the_first_replys_tool_steps(advanced=True)
