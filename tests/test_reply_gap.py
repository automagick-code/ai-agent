"""Text written before and after a tool step must not run together ("done.Next")."""
import unittest
from unittest import mock

from core import agent_loop


class ReplyGap(unittest.TestCase):
    def test_text_after_a_tool_step_starts_a_new_paragraph(self):
        rounds = []

        def fake(port, body, calls):
            rounds.append(1)
            if len(rounds) == 1:
                calls[0] = {"id": "1", "name": "read_file", "arguments": "{}"}
                yield {"type": "content", "text": "Saved your prompt."}
            else:
                yield {"type": "content", "text": "Next I look at the files."}

        with mock.patch.object(agent_loop, "_turn", fake):
            events = list(agent_loop.run(1, [{"role": "user", "content": "go"}], [], lambda n, a: "data"))
        reply = "".join(e["text"] for e in events if e["type"] == "content")
        self.assertIn("Saved your prompt.\n\nNext I look", reply)


if __name__ == "__main__":
    unittest.main()
