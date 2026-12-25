"""The long jobs (tasks/long_jobs.py): each can be done, each check tells right from wrong, and tasks/trail_try.py plays them both ways. No model: a stand-in answers."""
import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core.lang import app as lang_app
from tasks import long_prove, trail_try
from tasks.long_jobs import JOBS
from tasks.long_kit import world_size

NEW = [name for name in JOBS if name not in ("office", "forty", "twelve")]      # the lists have tests of their own: test_long_forty.py


class Jobs(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(len(NEW), 10)
        for name, job in ((n, JOBS[n]) for n in ("office", *NEW)):
            with self.subTest(name):
                self.assertTrue({"files", "before", "say", "between", "wishes", "clean", "good", "needs_web"} <= set(job))
                self.assertFalse(job["needs_web"])
                self.assertTrue(8 <= len([n for n in job["wishes"] if n[0] != "("]) <= 17)
                self.assertTrue(job["between"] and job["before"])
                self.assertEqual([n for n, _t in job["between"]], sorted(n for n, _t in job["between"]))
                self.assertNotRegex(job["say"], r"(?m)^\s*(?:\d+[.)]|-)\s")      # he writes loosely, no list
                self.assertEqual({job.get("comes_with", {}).get(x, x) for x in job["wishes"] if x not in job.get("from_start", ())} - set(job["good"]), set(), name)
                self.assertTrue(set(job.get("from_start", ())) | set(job.get("comes_with", {})) <= set(job["wishes"]))

    def test_more_than_the_window(self):
        for name in NEW:
            self.assertGreaterEqual(world_size(JOBS[name]["files"]), long_prove.SMALLEST, name)
        self.assertGreater(JOBS["club"]["files"]["club.py"].count("\n"), 2400)
        self.assertGreater(JOBS["till"]["files"]["old.py"].count("\n"), 550)

    def test_wrong_untouched_half_and_right(self):
        """Untouched: every wish is wrong. After half of the good solution: exactly those wishes are right. After all of it: all."""
        with ThreadPoolExecutor(4) as pool:
            for name, bad in zip(JOBS, pool.map(lambda n: long_prove.prove(JOBS[n]), JOBS)):
                with self.subTest(name):
                    self.assertEqual(bad, [])

    def test_not_told(self):
        """Job 10: everything done, but he was not told that the file is missing."""
        job = JOBS["bikes"]
        for says, want in (("All done!", False), ("I took the prices of 2027.", False), ("There is no list for 2027 in import, so the prices are unchanged.", True), ("prices_2027.csv doesn't exist", True)):
            self.assertEqual(job["wishes"]["told: no list for 2027"](SimpleNamespace(says=says)), want, says)


class Played(unittest.TestCase):
    """trail_try with a server that says what the script says."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top, test = Path(tmp.name), self
        self.script, self.seen = [], []

        class Model(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if d.get("stream"):
                    if "response_format" in d:
                        x = json.dumps(test.side(d))
                    else:
                        test.seen.append(d)
                        x = test.script.pop(0) if test.script else "Done."
                    delta = {"content": x} if isinstance(x, str) else {"content": x[2] if len(x) > 2 else "", "tool_calls": [{"index": 0, "id": "a", "function": {"name": x[0], "arguments": json.dumps(x[1])}}]}
                    body = f"data: {json.dumps({'choices': [{'delta': delta}]})}\n\ndata: [DONE]\n\n".encode()
                else:
                    body = json.dumps({"choices": [{"message": {"content": json.dumps(test.side(d))}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        base = self.top / "app"
        (base / "config").mkdir(parents=True)
        self.app = SimpleNamespace(base=base, settings=SimpleNamespace(load=lambda: {}), server=SimpleNamespace(status=lambda: {"port": self.port}))

    def side(self, d):
        """The side questions of the trail."""
        shape = d.get("response_format", {}).get("json_schema", {}).get("schema", {}).get("properties", {})
        if "kind" in shape:
            return {"kind": "only a question or a remark"}
        if "wishes" in shape:
            return {"wishes": [{"words": "x", "short": "all of it", "done_when": "it works"}]}
        if "is" in shape:
            return {"what": "it fails", "is": "a part of the step he is on, he is simply not finished"}
        return {k: {"changed_by": 0, "line": "", "call": 0, "state": "changed"} for k in shape}

    def play(self, only, **use):
        out = self.top / f"out{len(list(self.top.glob('out*')))}"
        out.mkdir()
        with mock.patch("tasks.lang_try.PLAY", self.top / "play"), mock.patch.dict(os.environ):
            trail_try.run(self.app, lang_app.asker(self.port), out, only, use=use)
        return out, (out / "summary.md").read_text(encoding="utf-8")

    def words_of_his(self):
        return [m["content"].split("\n\n[app note")[0] for m in self.seen[-1]["messages"] if m["role"] == "user" and not m["content"].startswith("[app note")]

    def test_what_he_says_in_between(self):
        look = ("list_folder", {"path": "."})
        job = JOBS["trips"]
        for way in ("plain", "trail"):
            self.seen.clear()
            self.script[:] = [look] * 12 + [(*look, "About 5 minutes.")] + [look] * 9 + ["Yes, the day first.", "All is done."] + (["All is done."] if way == "plain" else []) + ["Canberra."]      # with the trail "changed" is done, it is not sent back
            out, text = self.play((f"trips:{way}",), window=60000)
            self.assertIn(f"## trips, {way}: 1 of 9 wishes right, old tests pass; finished", text)
            self.assertIn("- right: the egg and australia", text)
            self.assertIn("- WRONG: pounds", text)
            his = self.words_of_his()
            for _n, said in job["between"]:
                self.assertEqual(his.count(said), 1, (way, said))
            self.assertIn(job["say"], his)
            self.assertIn(job["before"][0][0], his)
            at = [m["content"].split("\n\n[app note")[0] if m["role"] == "user" else m["role"] for m in self.seen[-1]["messages"]]
            self.assertEqual(at[:at.index(job["between"][0][1])].count("tool"), 12)
            self.assertTrue((out / f"trips-{way}.md").exists())

    def test_a_real_piece_of_work(self):
        """The good edits, done with the app's own tools by the stand-in, are seen by the checks."""
        file, edits = "workshop/messages.py", JOBS["bikes"]["good"]["message: what they pay"]["workshop/messages.py"]
        self.script[:] = [("edit_file", {"path": file, "old_text": a, "new_text": b}) for a, b in edits] + ["That is it. There is no prices_2027.csv."]
        _out, text = self.play(("plain",), job="bikes", window=60000)
        self.assertIn("## bikes, plain: 2 of 11 wishes right, old tests pass", text)
        self.assertIn("- right: message: what they pay", text)
        self.assertIn("- right: told: no list for 2027", text)

    def test_the_office_as_before(self):
        self.script[:] = ["Done."] * 9
        out, text = self.play(("plain",))
        self.assertIn("## plain: 0 of 11 wishes right, old tests pass; finished", text)
        self.assertTrue((out / "plain.md").exists())
        self.assertNotIn(trail_try.BETWEEN[1], self.words_of_his())             # 14 calls were never made
        self.assertEqual(trail_try.BETWEEN[0], 14)

    def test_a_wrong_name(self):
        with self.assertRaisesRegex(ValueError, "there is no bakery:trail"):
            self.play(("bakery:trail",))
        self.assertEqual([trail_try.which(*x) for x in (("trail", {}), ("plain", {"job": "shop"}), ("data:trail", {"job": "shop"}))], [("office", "trail"), ("shop", "plain"), ("data", "trail")])


if __name__ == "__main__":
    unittest.main()
