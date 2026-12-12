import json
import tempfile
import unittest
from pathlib import Path

from core import context_budget, lessons, reqlog, unsloth, usage
from core.command import split_custom


class Round4Tests(unittest.TestCase):
    def test_context_is_trimmed_but_keeps_goal_and_pairs(self):
        messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "THE GOAL"}]
        for n in range(20):
            messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": str(n)}]})
            messages.append({"role": "tool", "tool_call_id": str(n), "content": "x" * 3000})
        self.assertIs(context_budget.fit(messages, [], 1_000_000), messages)
        small = context_budget.fit(messages, [], 8000)
        self.assertLess(context_budget.estimate(small), 8000)
        self.assertEqual(small[1]["content"], "THE GOAL")
        for before, after in zip(small, small[1:]):
            if after["role"] == "tool":
                self.assertEqual(after["tool_call_id"], before["tool_calls"][0]["id"])
        self.assertEqual(small[-1]["content"], "x" * 3000)

    def test_lesson_is_remembered(self):
        base = Path(tempfile.mkdtemp())
        track = lessons.Tracker(base)
        track.failure("cp report.txt backup.txt", "exit code 1\n'cp' is not recognized")
        track.success("copy report.txt backup.txt")
        self.assertIn("This worked: `copy report.txt", lessons.note(base))
        lessons.set_plan(base, "1. test")
        self.assertIn("1. test", lessons.note(base))

    def test_unsloth_command_is_copied(self):
        event = ("Starting llama-server: C:\\u\\llama-server.exe -m C:\\M\\Qwen-Q4.gguf --port 5 -c 4096 --jinja "
                 '--chat-template-kwargs {"preserve_thinking": true} --api-key-file C:\\k --flash-attn on')
        root = Path(tempfile.mkdtemp())
        (root / "server.log").write_text(json.dumps({"event": event}) + "\n", encoding="utf-8")
        args = unsloth.last_args("D:\\x\\Qwen-Q4.gguf", root)
        self.assertEqual(split_custom(args), ["-c", "4096", "--jinja", "--chat-template-kwargs",
                                              '{"preserve_thinking": true}', "--flash-attn", "on"])
        with self.assertRaises(ValueError):
            unsloth.last_args("other.gguf", root)

    def test_usage_and_request_log(self):
        self.assertEqual(usage.event({"usage": {"total_tokens": 7}})["used"], 7)
        log = reqlog.Log()
        item = log.begin("POST", "/v1/chat/completions", b'{"messages":[{"role":"system","content":"sys"},{"role":"user","content":"hi"}]}')
        log.feed(item, b'data: {"model":"m","choices":[{"delta":{"content":"yo"}}]}\n')
        log.end(item, 200)
        got = log.items()[0]
        self.assertEqual((got["system"], got["reply"], got["model"]), ("sys", "yo", "m"))


if __name__ == "__main__":
    unittest.main()
