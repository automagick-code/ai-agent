"""The full history is kept between replies."""
import json
import unittest

from core import transcript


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


class TwoReplies(unittest.TestCase):
    def test_the_second_message_still_has_the_first_replys_tool_steps(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from core import agent_loop, usage
        from core.app import App
        from web import api_agent
        base = Path(tempfile.mkdtemp())
        app = App(base)
        (base / "a.txt").write_text("SECRET-CONTENT " * 20, encoding="utf-8")
        app.settings.update(folders=[str(base)])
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


if __name__ == "__main__":
    unittest.main()
