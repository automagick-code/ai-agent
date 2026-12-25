import json
import tempfile
import unittest
from pathlib import Path

from core import reqlog, unsloth, usage
from core.command import split_custom


class Round4Tests(unittest.TestCase):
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
