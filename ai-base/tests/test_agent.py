import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from core import agent_loop, agent_tools, agent_web, approvals, danger, permissions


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


class FakeApp:
    def __init__(self, base, **settings):
        self.base = base
        self.settings = mock.Mock(load=lambda: settings)


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = Path(self.tmp.name).resolve()
        self.root = top / "work"
        self.root.mkdir()
        self.access = permissions.Access(FakeApp(top / "app", folders=[str(self.root)]))

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, name, **args):
        return agent_tools.run(self.access, name, args)

    def gate(self, name, **args):
        return agent_tools.gate(self.access, name, args)

    def test_files_and_delete(self):
        self.call("write_file", path="a/b.txt", content="one\r\ntwo\r\n")
        self.call("edit_file", path="a/b.txt", old_text="one\ntwo", new_text="three")
        self.assertIn("b.txt:1", self.call("search_files", text="three"))
        self.assertIsNone(self.gate("write_file", path="a/b.txt", content=""))
        self.assertIsNone(self.gate("delete", path="a"))
        self.call("delete", path="a/b.txt")
        self.assertTrue(self.access.last_trash.is_file())
        self.assertFalse((self.root / "a" / "b.txt").exists())
        with self.assertRaises(ValueError):
            self.gate("delete", path=".")

    def test_folder_limits(self):
        outside = str(self.root.parent / "x.txt")
        self.access.opt.saved = {"file.outside.change": "no", "file.mine.change": "no"}      # mine: Windows keeps its temporary folder there
        with self.assertRaises(ValueError):
            self.call("write_file", path=outside, content="x")
        self.access.any = True
        self.access.opt.saved = {"file.outside.change": "no"}
        self.call("write_file", path=outside, content="x")
        with self.assertRaises(ValueError):
            self.call("write_file", path=str(self.access.protected / "settings.json"), content="{}")

    def test_switched_off_tool_is_refused(self):
        self.access.modes["change"] = "off"
        with self.assertRaises(ValueError):
            self.gate("write_file", path="a", content="")
        self.assertNotIn("write_file", [s["function"]["name"] for s in agent_tools.specs(self.access.modes)])

    def test_commands(self):
        (self.root / "wipe.py").write_text("import shutil\nshutil.rmtree('x')\n")
        self.assertIsNone(self.gate("run_command", command="echo model format"))
        self.assertIsNone(self.gate("run_command", command="python wipe.py"))
        self.access.modes["delete"] = "ask"
        self.assertIn("Deleting", self.gate("run_command", command="python wipe.py")["summary"])
        for bad in (r"del /q C:\Windows\System32\*", "format c: /q", r"rmdir /s /q C:" + "\\", "rm -rf /"):
            self.assertTrue(danger.inspect(bad, self.root)[1], bad)
        self.assertFalse(danger.inspect(r'del "C:\work\old.txt"', self.root)[1])
        self.access.modes["delete"] = "off"
        with self.assertRaises(ValueError):
            self.gate("run_command", command="rm a")
        self.assertIn("hi", self.call("run_command", command=f'"{sys.executable}" -c "print(\'hi\')"'))
        with self.assertRaises(ValueError):
            self.call("run_command", command="definitely-not-a-program")

    def test_python_del_statement_is_not_a_delete(self):
        (self.root / "ok.py").write_text("d = {1: 2}\ndel d[1]\n")
        self.assertFalse(danger.inspect("python ok.py", self.root)[0])

    def test_approval(self):
        for allowed in (True, False):
            steps = approvals.wait({"summary": "s"})
            question = next(steps)
            approvals.answer(question["id"], allowed)
            with self.assertRaises(StopIteration) as done:
                next(steps)
            self.assertIs(done.exception.value, allowed)

    def test_local_addresses_blocked(self):
        for url in ("http://127.0.0.1:8137/", "http://192.168.1.1/", "file:///c:/x"):
            with self.assertRaises(ValueError):
                agent_web.check_url(url)

    def test_search_falls_back(self):
        html = ('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.com">T</a>'
                '<a class="result__snippet" href="#">S</a>')
        with mock.patch.object(agent_web, "_tavily", side_effect=ValueError("limit")), \
                mock.patch.object(agent_web, "_get", return_value=(html, "text/html")):
            self.assertEqual(agent_web.search("q"), "T\nhttps://a.com\nS")

    def test_loop_runs_tool_then_answers(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            events = list(agent_loop.run(srv.server_address[1], [{"role": "user", "content": "go"}], [],
                                         lambda name, args: agent_tools.run(self.access, name, args)))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual([e["type"] for e in events], ["tool", "content"])
        self.assertEqual((self.root / "n.txt").read_text(), "hi")


if __name__ == "__main__":
    unittest.main()
