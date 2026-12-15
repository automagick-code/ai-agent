"""The 2026-12-14 hang, live status, Stop, and the full request on the API screen."""
import json
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from agent_memory import context, db, memory, tasks
from core import live, reqlog
from core.longtask import LongTask


class HangTest(unittest.TestCase):
    def test_long_goal_with_a_saved_memory_does_not_loop_forever(self):
        db.set_path(str(Path(tempfile.mkdtemp()) / "m.db"))
        db.init_schema()
        goal = tasks.create_goal(tasks.create_project("p"), "word " * 3000)
        task = tasks.add_task(goal, "Save the prompt")
        memory.memory_write("decision", "k", "run tests from ai-base", scope="global")
        out = []
        worker = threading.Thread(target=lambda: out.append(context.build_context(goal_id=goal, task_id=task,
                                                                                budget_tokens=800)), daemon=True)
        worker.start()
        worker.join(5)
        self.assertTrue(out, "build_context never returned")

    def test_long_goal_is_shortened_in_notes(self):
        job = LongTask(str(Path(tempfile.mkdtemp()) / "m.db"))
        job.start("word " * 3000)
        self.assertLess(len(job.plan_text()), 300)


class LiveTest(unittest.TestCase):
    def test_slow_work_reports_and_returns(self):
        def run():
            return (yield from live.call("Working", lambda: time.sleep(0.2) or 7))

        with mock.patch.object(live, "TICK", 0.05):
            steps = run()
            events = []
            try:
                while True:
                    events.append(next(steps))
            except StopIteration as end:
                result = end.value
        self.assertEqual(result, 7)
        self.assertEqual(events[0]["text"], "Working")

    def test_stop_cuts_the_connection_to_a_silent_model(self):
        cut = threading.Event()

        class Model(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"data: one\n")
                self.connection.settimeout(5)
                if not self.connection.recv(1):
                    cut.set()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with mock.patch.object(live, "TICK", 0.05):
            lines = live.lines(urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/"))
            self.assertEqual(next(line for line in lines if line), b"data: one\n")
            self.assertIsNone(next(lines))
            lines.close()
        self.assertTrue(cut.wait(3))


class ApiScreenTest(unittest.TestCase):
    def test_keeps_everything_sent_and_received(self):
        log = reqlog.Log()
        body = {"messages": [{"role": "system", "content": "rules"}, {"role": "user", "content": "x" * 5000 + "END"}],
                "tools": [{"function": {"name": "memory"}}]}
        item = log.begin("POST", "/v1/chat/completions", json.dumps(body).encode())
        for piece in ('{"name":"write_file","arguments":"{\\"path\\""}', '{"arguments":":1}"}'):
            chunk = '{"choices":[{"delta":{"tool_calls":[{"index":0,"function":%s}]}}]}' % piece
            log.feed(item, f"data: {chunk}\n\n".encode())
        self.assertIn("write_file", log.one(item["id"])["reply"])      # visible while still running
        log.end(item, 200)
        full = log.one(item["id"])
        self.assertIn("END", full["sent"])
        self.assertIn("memory", full["sent"])
        self.assertIn('{"path":1}', full["reply"])
        self.assertNotIn("sent", log.items()[0])


if __name__ == "__main__":
    unittest.main()
