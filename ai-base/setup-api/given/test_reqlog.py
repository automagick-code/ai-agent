import unittest

from core import reqlog


class LogTest(unittest.TestCase):
    def test_records_a_request(self):
        log = reqlog.Log()
        item = log.begin("POST", "/v1/chat/completions", b'{"messages":[{"role":"user","content":"hello"}]}')
        log.feed(item, b'{"choices":[{"finish_reason":"stop"}],"timings":{"predicted_n":5,"predicted_per_second":12.34}}')
        log.end(item, 200)
        got = log.items()[0]
        self.assertEqual((got["prompt"], got["state"], got["output_tokens"], got["tokens_per_second"], got["stop"]),
                         ("hello", "completed", 5, 12.3, "stop"))

    def test_ignores_other_calls(self):
        self.assertIsNone(reqlog.Log().begin("GET", "/props", None))
