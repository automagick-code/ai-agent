"""The tests with the real model as they are started: from the inbox (web/bench_inbox.py) and from the Tools page (web/api_bench.py). Requests are taken one at a time, wait while something runs or the model is not ready, and end in done/ with their outcome."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core.watchdog import Presence
from web import api  # noqa: F401  (loads the web modules in the right order)
from web import api_bench, api_control, api_modelpics, api_speed, bench_inbox
from tasks import chat_try, stack_try


class Inbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = "ready"
        self.app = SimpleNamespace(base=Path(tmp.name), settings=SimpleNamespace(load=lambda: {"agent": {"idle.when": "away", "idle.busy": 100}}), server=SimpleNamespace(status=lambda: {"state": self.state, "key": "m1", "port": 1}))
        self.box = bench_inbox.folder(self.app)
        self.box.mkdir(parents=True)
        self.go, self.ran, self.speeding = threading.Event(), [], False

        def play(app, out, only, stop, use, times):
            self.ran.append((only, use, times))
            (out / "summary.md").write_text("# fine", encoding="utf-8")
            while not self.go.wait(.01) and not stop():
                pass
        for what in (mock.patch.object(stack_try, "run", play), mock.patch.object(chat_try, "run", play), mock.patch.dict(api_bench._state, running=False, folder="", error=""),
                     mock.patch.object(api_modelpics, "refuse_while_busy", lambda app: None), mock.patch.object(api_speed, "busy", lambda app: self.speeding)):
            what.start()
            self.addCleanup(what.stop)
        self.addCleanup(self.end)

    def end(self):
        self.go.set()
        for _ in range(300):
            if not api_bench._state["running"]:
                return
            time.sleep(.01)
        self.fail("it did not end")

    def put(self, name, **req):
        (self.box / name).write_text(json.dumps(req), encoding="utf-8")

    def outcome(self, name):
        return json.loads((self.box / "done" / name).read_text(encoding="utf-8"))["outcome"]

    def step(self):
        return bench_inbox.step(self.app)

    def test_a_test_from_the_inbox(self):
        self.assertEqual(self.step(), "empty")
        self.assertFalse(bench_inbox.busy(self.app))
        self.put("1.json", do="compose", set="lang", part="stack", only=["forty"], use={"window": 100000}, times=2)
        self.put("2.json", do="compose", set="lang", part="chat")
        self.assertTrue(bench_inbox.busy(self.app))       # 12-19: the app quit before it had taken the request
        self.state = "loading"
        self.assertEqual(self.step(), "waiting for the model")
        self.state = "ready"
        self.assertEqual((self.step(), self.step()), ("compose", "busy"))
        now = json.loads((self.box / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(set(now), {"time", "app_started", "code_newer_than_app", "model", "model_key", "bench", "last_bench", "waiting", "keep_testing"})
        self.assertEqual((now["bench"]["running"], now["bench"]["now"], now["waiting"], now["last_bench"]), (True, "forty, 2 times", ["2.json"], now["bench"]["folder"]))
        self.assertTrue(self.outcome("1.json").startswith("started: "))
        self.assertEqual(Path(now["last_bench"]).parent, self.app.base / "logs" / "compose")
        self.end()
        self.assertEqual(self.step(), "compose")
        self.end()
        self.assertEqual(self.ran, [(("forty",), {"window": 100000}, 2), (tuple(x for x in chat_try.TALKS if x != "input" and not x.startswith("ev_")), {}, 1)])

    def test_stop_goes_first(self):
        self.put("1.json", do="compose", set="lang", part="stack")
        self.step()
        self.put("2.json", do="restart")
        self.put("3.json", do="stop")
        self.assertEqual(self.step(), "stop")
        self.assertIn("stopping", self.outcome("3.json"))
        for _ in range(300):
            if not api_bench._state["running"]:
                break
            time.sleep(.01)
        self.assertFalse(self.go.is_set() or api_bench._state["running"])
        with mock.patch.object(api_control, "restart") as restart:
            self.assertEqual(self.step(), "restart")
        restart.assert_called_once()
        self.put("4.json", do="stop")
        self.step()
        self.assertEqual(self.outcome("4.json"), "nothing was running")

    def test_what_is_refused(self):
        for name, req, why in (("1.json", dict(do="compose", part="bare"), "no test part"), ("2.json", dict(do="compose", part="stack", only=["bakery"]), "no test bakery"), ("3.json", dict(do="compose", part="chat", times="x"), "invalid literal")):
            self.put(name, **req)
            self.assertEqual(self.step(), "refused")
            self.assertIn(why, self.outcome(name))
        self.put("4.json", do="probe")
        self.assertEqual(self.step(), "unknown")
        (self.box / "5.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.step(), "bad")
        self.assertEqual(self.ran, [])
        self.speeding = True
        self.put("6.json", do="restart")
        self.assertEqual(self.step(), "busy")

    def test_the_page(self):
        first = api_bench.status(self.app, {})
        self.assertEqual((first["summary"], first["folder"], first["tests"]["chat"]), ("", "", [*chat_try.TALKS, "own"]))
        api_bench.start(self.app, {"body": {"part": "chat", "only": ["files"]}})
        with self.assertRaisesRegex(ValueError, "already"):
            api_bench.start(self.app, {"body": {"part": "chat"}})
        self.end()
        self.assertEqual(api_bench.status(self.app, {})["summary"], "# fine")
        with mock.patch.object(chat_try, "run", side_effect=OSError("disk")):
            api_bench.start(self.app, {"body": {"part": "chat"}})
            self.end()
        self.assertEqual(api_bench.status(self.app, {})["error"], "OSError: disk")

    def test_no_idle_timeout(self):
        now = [0.0]
        p = Presence(clock=lambda: now[0])
        p.ping()
        now[0] = 10 * 24 * 3600
        self.assertFalse(p.expired())
        p.closed()
        now[0] += 7
        self.assertTrue(p.expired())


if __name__ == "__main__":
    unittest.main()
