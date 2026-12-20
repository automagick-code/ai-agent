"""The probe (tasks/probe.py): variants are built as written, replies are counted per variant, a broken variant stops before
any model time. Also the bench's "restart first" check."""
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tasks import bench, probe

PROMPT = {"messages": [{"role": "system", "content": "Rules\n- Test your work before you say it is done.\n- Be kind."},
                       {"role": "user", "content": "rename it"},
                       {"role": "user", "content": "[app note] YOU ARE HERE: step 3\nWHEN DONE: call done."}],
          "specs": [{"type": "function", "function": {"name": n, "description": n, "parameters": {"type": "object", "properties": {}}}}
                    for n in ("write_file", "done")]}


class Model(BaseHTTPRequestHandler):
    """Calls done when the system prompt no longer says 'Test your work', else write_file."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        name = "write_file" if "Test your work" in req["messages"][0]["content"] else "done"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for d in ({"reasoning_content": f"I will call {name}."},
                  {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": name, "arguments": "{}"}}]}):
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": d}]}).encode() + b"\n\n")
        self.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"tool_calls"}]}\n\ndata: [DONE]\n\n')


class Probe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sets = Path(self.tmp.name) / "probes"
        self.sets.mkdir()
        (self.sets / "p.prompt.json").write_text(json.dumps(PROMPT), encoding="utf-8")
        self.was = probe.SETS
        probe.SETS = self.sets
        self.addCleanup(setattr, probe, "SETS", self.was)

    def write(self, variants):
        (self.sets / "p.json").write_text(json.dumps({"prompt": "p.prompt.json", "expect": ["done"], "variants": variants}), encoding="utf-8")

    def test_variants_are_built(self):
        self.write([])
        spec, prompt = probe.load("p")
        body = probe.build(prompt, {"name": "x", "system_cut": ["\n- Test your work before you say it is done."], "note_add": "AFTER DONE: tests.",
                                    "tools": ["done"], "spec_add": {"done": {"param": {"left": {"type": "string"}}}}})
        self.assertNotIn("Test your work", body["messages"][0]["content"])
        self.assertTrue(body["messages"][-1]["content"].endswith("AFTER DONE: tests."))
        self.assertEqual([s["function"]["name"] for s in body["tools"]], ["done"])
        self.assertIn("left", body["tools"][0]["function"]["parameters"]["properties"])
        self.assertIn("Test your work", PROMPT["messages"][0]["content"])          # the saved prompt itself is untouched
        with self.assertRaises(ValueError):
            probe.build(prompt, {"name": "bad", "system_cut": ["not in the prompt"]})
        self.assertEqual(probe.sets(), ["p"])

    def test_replies_are_counted(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.write([{"name": "as is"}, {"name": "cut", "system_cut": ["\n- Test your work before you say it is done."]}])
        out = Path(self.tmp.name) / "out"
        text = probe.run(server.server_address[1], "p", 2, out)
        self.assertIn("| as is | 0/2 | write_file 2 |", text)
        self.assertIn("| cut | 2/2 | done 2 |", text)
        replies = (out / "replies.md").read_text(encoding="utf-8")
        self.assertIn("I will call done.", replies)
        self.assertEqual(replies.count("## "), 4)

    def test_bench_refuses_old_code(self):
        self.assertEqual(bench.stale(time.time() + 60), "")
        newest, name = bench.newest_code()
        self.assertIn("Restart the app", bench.stale(newest - 600))


if __name__ == "__main__":
    unittest.main()
