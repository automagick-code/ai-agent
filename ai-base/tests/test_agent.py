import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import agent_loop, agent_tools, agent_web


class Model(BaseHTTPRequestHandler):
    """First asks to write a file (in two pieces, like llama-server), then answers."""

    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.end_headers()
        if req["messages"][-1]["role"] == "tool":
            deltas = [{"content": "done"}]
        else:
            deltas = [{"tool_calls": [{"index": 0, "id": "a", "function": {"name": "write_file", "arguments": '{"path":"n.txt",'}}]},
                      {"tool_calls": [{"index": 0, "function": {"arguments": '"content":"hi"}'}}]}]
        for d in deltas:
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": d}]}).encode() + b"\n\n")


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve() / "work"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, name, **args):
        return agent_tools.run(self.root, name, args, list(agent_tools.GROUPS))

    def test_files_and_backup(self):
        self.call("write_file", path="a/b.txt", content="one\r\ntwo\r\n")
        self.call("edit_file", path="a/b.txt", old_text="one\ntwo", new_text="three")
        self.assertIn("three", self.call("read_file", path="a/b.txt"))
        self.assertIn("a/b.txt:1", self.call("search_files", text="three"))
        self.assertEqual(len(list((self.root / ".backup").iterdir())), 1)

    def test_cannot_leave_work_folder(self):
        for path in ("../x.txt", str(self.root.parent / "x.txt")):
            with self.assertRaises(ValueError):
                self.call("write_file", path=path, content="x")

    def test_switched_off_tool_is_refused(self):
        with self.assertRaises(ValueError):
            agent_tools.run(self.root, "write_file", {"path": "a", "content": ""}, ["read"])

    def test_local_addresses_blocked(self):
        for url in ("http://127.0.0.1:8137/", "http://192.168.1.1/", "file:///c:/x"):
            with self.assertRaises(ValueError):
                agent_web.check_url(url)

    def test_search_results_are_read(self):
        html = ('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.com">T</a>'
                '<a class="result__snippet" href="#">S</a>')
        self.assertEqual(agent_web.parse_results(html), "T\nhttps://a.com\nS")

    def test_loop_runs_tool_then_answers(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            events = list(agent_loop.run(srv.server_address[1], [{"role": "user", "content": "go"}], [],
                                         lambda name, args: self.call(name, **args)))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual([e["type"] for e in events], ["tool", "content"])
        self.assertEqual((self.root / "n.txt").read_text(), "hi")


if __name__ == "__main__":
    unittest.main()
