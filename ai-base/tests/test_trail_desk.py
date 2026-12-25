"""The command desk inside the worker's loops: the real chat with lang.way = "trail" (web/api_agent.py, a fake model server) and the test loop (tasks/trail_try.py)."""
import json
import os
import re
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import approvals, desk_build, desk_run, policy, trail_chat, transcript, undo
from tests.test_desk_run import project
from web import api_agent

NOISY = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_loud(self):\n        for n in range(400):\n            print('line', n, 'x' * 40)\n        self.assertEqual(1, 2)\n"
WINDOWS = os.name == "nt"


class Model(BaseHTTPRequestHandler):
    """Says what stands in the script; a list = several calls in one turn. Side questions get an answer that fits their shape."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        d, me = json.loads(self.rfile.read(int(self.headers["Content-Length"]))), self.server
        self.send_response(200)
        self.end_headers()
        if not d.get("tools"):
            said = self.side(d)
            if not d.get("stream"):
                self.wfile.write(json.dumps({"choices": [{"message": {"content": said}}]}).encode())
                return
            deltas = [{"content": said}]
        else:
            me.seen.append(d)
            x = me.script.pop(0) if me.script else "Ready."
            calls = [x] if isinstance(x, tuple) else x
            deltas = [{"content": x}] if isinstance(x, str) else [{"tool_calls": [{"index": n, "id": f"c{len(me.seen)}_{n}", "function": {"name": c[0], "arguments": json.dumps(c[1])}}]} for n, c in enumerate(calls)]
        for q in deltas:
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": q}]}).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")

    def side(self, d) -> str:
        shape = ((d.get("response_format") or {}).get("json_schema") or {}).get("schema", {}).get("properties", {})
        self.server.sides.append(sorted(shape))
        if "mend" in shape:
            return json.dumps(self.server.mend)
        if "wishes" in shape:
            return json.dumps({"wishes": [{"words": "the shop", "short": "shop", "done_when": "it runs"}]})
        if "kind" in shape:
            return json.dumps({"kind": "only a question or a remark"})
        if "is" in shape:
            return json.dumps({"what": "it fails", "is": "a part of the step he is on, he is simply not finished"})
        return json.dumps({k: {"changed_by": 0, "line": self.server.line, "call": 1, "state": "works" if self.server.line else "changed"} for k in shape})


class Chat(unittest.TestCase):
    def setUp(self):
        clean = mock.patch.dict(os.environ)
        clean.start()
        self.addCleanup(clean.stop)
        os.environ.pop("PYTHONPATH", None)
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.root = project(self.top / "work")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.server.line = ""
        self.server.script, self.server.seen, self.server.sides, self.server.mend = [], [], [], {"mend": "it can not be mended here", "command": "", "why": "no"}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.agent = {"lang.way": "trail", "learn.on": False}
        self.app = SimpleNamespace(base=self.top / "app", settings=SimpleNamespace(load=lambda: {"folders": [str(self.root)], "check_edits": False, "agent": self.agent}),
                                   server=SimpleNamespace(status=lambda: {"port": self.server.server_port, "ctx": 32000}), model_config=None)
        (self.app.base / "config").mkdir(parents=True)
        self.fits, real = [], trail_chat.Fit

        def fit(*a, **k):
            self.fits.append(real(*a, **k))
            return self.fits[-1]
        self.enterContext(mock.patch.object(trail_chat, "Fit", fit))
        self.ran, run = [], __import__("core.shell", fromlist=["run"]).run

        def spy(command, *a, **k):
            self.ran.append(command)
            return run(command, *a, **k)
        self.enterContext(mock.patch("core.shell.run", spy))

    def chat(self, *script, answers=(), said="please mend the shop", before=()):
        """One message of the user; answers: what he presses, one after the other."""
        self.server.script[:], self.asked, answers, self.events = script, [], list(answers), []
        for ev in api_agent.run(self.app, self.server.server_port, [*before, {"role": "user", "content": said}], None, "c1"):
            self.events.append(ev)
            if ev["type"] == "approve":
                self.asked.append(ev)
                approvals.answer(ev["id"], answers.pop(0))
        self.fit = self.fits[-1]
        return [m["content"] for m in self.server.seen[-1]["messages"] if m["role"] == "tool"]

    def cards(self):
        return [(e["name"], e["ok"]) for e in self.events if e["type"] == "tool"]

    def same_numbers(self, tools):
        """The number in the label, in the record and in look_again are one."""
        for n, text in enumerate(tools, 1):
            self.assertIn(f", call {n}: ", text.split("\n")[0])
            self.assertIn(text.split("\n")[0], self.fit.t.kept[n])

    # ---------- the chat ----------
    def test_a_typo_is_mended(self):
        tools = self.chat(("run_command", {"command": "python mian.py"}), ("run", {"what": "tests"}), ("run_command", {"command": "python mian.py"}), "Ready.")
        names = [t["function"]["name"] for t in self.server.seen[0]["tools"]]
        self.assertIn("run", names)
        self.assertNotIn("run_command", names)      # only one way to run something (his word, 12-24 16:40)
        self.assertTrue(tools[0].startswith("[run_command, call 1: WORKED]\nWORKED: python main.py"), tools[0])
        self.assertIn("Corrected by the app", tools[0])
        self.assertIn("cost 3.9", tools[0])
        self.assertIn("Ran 2 tests: OK", tools[1])
        self.assertEqual(self.ran[0], "python mian.py")
        self.assertEqual(self.fit.t.faults, {})
        self.assertFalse(any(r["bad"] for r in self.fit.t.rows))
        self.assertTrue(next(r["text"] for r in self.fit.t.rows if r["call"] == 1).startswith("call 1: ran: python main.py\n    it said: Corrected by the app"))
        self.assertIn("Ran 2 tests in", self.fit.t.kept[2])
        self.assertEqual(self.cards(), [("run_command", True)] * 3)
        self.assertEqual([e["detail"] for e in self.events if e["type"] == "tool"][0], "python main.py")
        self.same_numbers(tools)
        self.assertNotIn(["is", "what"], self.server.sides)                  # no side trip for a typo

    def test_the_numbers_go_on_in_the_next_message(self):
        self.server.line = "cost 3.9"                 # shown at once, so the trail sends nobody back
        self.chat(("run", {"what": "program"}), "Ready.")
        told = "".join(e["text"] for e in self.events if e["type"] == "content").strip()
        before = [{"role": "user", "content": "please mend the shop"}, {"role": "assistant", "content": told}]
        self.assertTrue(transcript.load(self.app.base, "c1", [*before, {"role": "user", "content": "x"}]), told)
        tools = self.chat(("run", {"what": "program", "target": "main.py", "args": ["boom"]}), ("look_again", {"call": 2}), "Ready.", said="and again", before=before)
        self.assertIn("call 2: FAILED]", tools[1])
        self.assertIn("ZeroDivisionError", tools[2])
        self.assertIn("call 2: FAILED]", self.fit.t.kept[2])

    def test_failing_tests_are_the_workers(self):
        (self.root / "tests/test_loud.py").write_text(NOISY)
        tools = self.chat(("run", {"what": "tests"}), ("look_again", {"call": 1}), "Ready.")
        self.assertEqual(len(self.ran), 1)
        self.assertNotIn(["command", "mend", "why"], self.server.sides)
        self.assertTrue(tools[0].startswith("[run_command, call 1: FAILED]"), tools[0])
        self.assertIn("Ran 3 tests: FAILED (failures=1)", tools[0])
        self.assertIn("AssertionError: 1 != 2", tools[0])
        self.assertNotIn("line 200 x", tools[0])
        self.assertLess(len(tools[0]), 2500)
        self.assertIn("look_again with call 1", tools[0])
        self.assertIn("line 200 x", self.fit.t.kept[1])
        self.assertIn("line 399 x", self.fit.t.kept[1])
        self.assertIn("line 399 x", tools[1])
        self.assertEqual([f["times"] for f in self.fit.t.faults.values()], [1])
        self.same_numbers(tools)

    def test_not_mended_counts_once(self):
        tools = self.chat(("run_command", {"command": "python -c \"print('a)\""}), "Ready.")
        self.assertIn("call 1: FAILED]", tools[0])
        self.assertIn(["command", "mend", "why"], self.server.sides)
        self.assertEqual([f["times"] for f in self.fit.t.faults.values()], [1])
        tools = self.chat(("run", {"what": "tests", "target": "tests/test_zzzz.py"}), "Ready.")
        self.assertIn("nothing was run", tools[-1])
        self.assertEqual([e["detail"] for e in self.events if e["type"] == "tool"], ["run tests tests/test_zzzz.py"])

    def test_failed_twice_and_right_in_one_turn(self):
        bad = ("run", {"what": "program", "args": ["boom"]})
        tools = self.chat(bad, [bad, ("run", {"what": "program"})], "Ready.")
        self.assertIn("call 3: WORKED]", tools[2])

    def test_he_says_no(self):
        self.agent["tool.run_command"] = "ask"
        tools = self.chat(("run_command", {"command": "python main.py"}), ("run", {"what": "tests"}), "Ready.", answers=[False, False])
        self.assertEqual((self.ran, len(self.asked)), ([], 2))
        self.assertTrue(tools[0].startswith("[run_command, call 1: NOT RUN]\nThe user denied this"), tools[0])
        self.assertEqual(self.cards(), [("run_command", False)] * 2)
        self.assertNotIn(["is", "what"], self.server.sides)
        self.same_numbers(tools)

    def test_a_mended_command_is_asked_about_too(self):
        self.agent["tool.run_command"] = "ask"
        tools = self.chat(("run_command", {"command": "python mian.py"}), "Ready.", answers=[True, True])
        self.assertEqual([a["detail"] for a in self.asked], ["python mian.py", "python main.py"])
        self.assertIn("the app corrected this command; the model wrote: python mian.py", self.asked[1]["summary"])
        self.assertIn("call 1: WORKED]", tools[0])
        self.ran.clear()
        self.chat(("run_command", {"command": "python mian.py"}), "Ready.", answers=[True, False])
        self.assertEqual((self.ran, len(self.asked)), (["python mian.py"], 2))         # denied: nothing else is tried
        last = [m["content"] for m in self.server.seen[-1]["messages"] if m["role"] == "tool"][-1]
        self.assertIn("NOT RUN]\nThe user denied this", last)
        self.assertIn("would run this in its place: python main.py", last)

    def only_mended(self, answer):
        """His switches let the first command through, but not what the app made of it."""
        real = policy.command

        def command(access, text, cwd):
            verdict = real(access, text, cwd)
            if "main.py" in text:
                verdict.add(answer, "start the main program", text)
            return verdict
        return mock.patch.object(policy, "command", command)

    def test_only_the_mended_one_needs_a_yes(self):
        with self.only_mended("ask"):
            tools = self.chat(("run_command", {"command": "python mian.py"}), "Ready.", answers=[True])
            self.assertEqual((len(self.asked), len(self.ran)), (1, 2))
            self.assertIn("WORKED]", tools[0])
            self.ran.clear()
            self.chat(("run_command", {"command": "python mian.py"}), "Ready.", answers=[False])
            self.assertEqual(self.ran, ["python mian.py"])

    def test_nobody_answers(self):
        self.agent["answers.wait"] = 5
        with self.only_mended("ask"), mock.patch.object(approvals, "answer", lambda *a: None):
            tools = self.chat(("run_command", {"command": "python mian.py"}), "Ready.", answers=[True])
        self.assertIn("did not answer in time. It is on their list now", tools[0])
        self.assertEqual(self.ran, ["python mian.py"])

    def test_think_twice_goes_to_the_model(self):
        with self.only_mended("think"):
            tools = self.chat(("run_command", {"command": "python mian.py"}), ("run_command", {"command": "python main.py", "why": "it is what the job needs"}), ("run", {"what": "program", "args": ["low"]}), ("run", {"what": "program", "args": ["low"], "why": "needed"}), "Ready.")
        self.assertEqual(self.asked, [])
        self.assertIn("NOT RUN]\nThink twice first", tools[0])
        self.assertIn("in its place: python main.py", tools[0])
        self.assertIn("WORKED]", tools[1])
        self.assertIn("Think twice first", tools[2])
        self.assertIn("WORKED]", tools[3])
        self.assertEqual(self.ran, ["python mian.py", "python main.py", "python main.py low"])

    def test_stop_while_he_is_asked(self):
        self.agent["tool.run_command"] = "ask"
        self.server.script[:] = [("run_command", {"command": "python main.py"})]
        events = api_agent.run(self.app, self.server.server_port, [{"role": "user", "content": "please mend the shop"}], None, "c1")
        for ev in events:
            if ev["type"] == "approve":
                break
        events.close()
        for t in threading.enumerate():
            if getattr(t, "gone", False):
                t.join(5)
                self.assertFalse(t.is_alive())
        self.assertEqual(self.ran, [])

    def test_files_and_undo(self):
        (self.root / "gen.py").write_text("open('made.txt', 'w').write('x')\n")
        tools = self.chat(("run", {"what": "program", "target": "gen.py"}), "Ready.")
        self.assertRegex(tools[0], r"\[Files in .*made\.txt")
        self.assertTrue(any(e["type"] not in ("tool", "content", "status", "usage") and "made.txt" in json.dumps(e, default=str) for e in self.events), self.events)
        row = next(r for r in undo.sets(self.app.base, "c1") if r["files"])
        undo.switch(self.app.base, "c1", row["id"], True)
        self.assertFalse((self.root / "made.txt").exists())

    def test_what_the_model_gives_besides(self):
        (self.root / "env.py").write_text("import os\nprint('it is', os.environ.get('SHOP'))\n")
        tools = self.chat(("run_command", {"command": "python env.py", "env": {"SHOP": "open"}}), ("run_command", {"command": "python mian.py", "cwd": "nowhere"}), "Ready.")
        self.assertIn("it is open", tools[0])
        self.assertIn(", call 2: ", tools[1])

    @unittest.skipIf(WINDOWS, "a command of Linux")
    def test_nothing_found_is_no_fault(self):
        tools = self.chat(("run_command", {"command": "grep zebra main.py"}), ("run_command", {"command": "cat nope.txt"}), "Ready.")
        self.assertIn("call 1: WORKED]", tools[0])
        self.assertIn("call 2: WORKED]\nThere was nothing to find: cat nope.txt", tools[1])
        self.assertEqual(self.fit.t.faults, {})

    def test_a_long_job_may_test_often(self):
        tools = self.chat(*[("run", {"what": "tests"})] * 7, "Ready.")
        self.assertEqual(len(tools), 7)
        self.assertEqual(self.server.script, [])

    def test_commands_switched_off(self):
        self.agent["tool.run_command"] = "off"
        self.chat("Ready.")
        self.assertNotIn("run", [t["function"]["name"] for t in self.server.seen[0]["tools"]])

    def test_the_project_of_the_chat(self):
        self.chat("Ready.")
        self.assertIsNone(self.fit.desk.project)
        with mock.patch.object(api_agent.goals, "open_for", lambda base, chat: SimpleNamespace(project_id=7)):
            self.assertEqual(self.fit.desk.project, 7)

    # ---------- the test loop ----------
    def loop(self, *script, **use):
        from tasks import trail_try
        self.server.script[:], out = script, self.top / "out"
        out.mkdir(exist_ok=True)
        with mock.patch("tasks.lang_try.PLAY", self.top / "play"):
            trail_try.run(self.app, None, out, ("trail",), use={"window": 20000, **use})
        return (out / "summary.md").read_text(encoding="utf-8"), (out / "trail.md").read_text(encoding="utf-8")

    def test_the_test_loop(self):
        said, page = self.loop(("run_command", {"command": "python mian.py low"}), ("run", {"what": "tests"}), ("look_again", {"call": 2}), "Ready.", "Ready.", "Ready.", desk=True)
        self.assertNotIn("BROKE", said, page[-3000:])
        self.assertIn("run", [t["function"]["name"] for t in self.server.seen[0]["tools"]])
        tools = [m["content"] for m in self.server.seen[-1]["messages"] if m["role"] == "tool"]
        self.assertTrue(tools[0].startswith("WORKED: python main.py low"), tools[0])
        self.assertRegex(tools[2], r"Ran \d+ tests? in")
        self.assertIn("DESK: WORKED python main.py low", page)

    def test_the_test_loop_without_the_desk(self):
        said, page = self.loop(("run_command", {"command": "python mian.py low"}), "Ready.", "Ready.", "Ready.")
        self.assertNotIn("BROKE", said)
        self.assertNotIn("run", [t["function"]["name"] for t in self.server.seen[0]["tools"]])
        self.assertIn("error: exit code 2", page)


if __name__ == "__main__":
    unittest.main()
