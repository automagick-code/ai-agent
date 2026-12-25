import json
import tempfile
import unittest
from pathlib import Path

from core import reqlog, usage
from core.command import split_custom


class Round4Tests(unittest.TestCase):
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
