"""The bench inbox: requests in config/bench_inbox are taken one at a time, wait while something runs or the model is not
ready, and end in done/ with their outcome; status.json is written every look. Also: bench runs get no saved memories."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import promptbuild
from core.watchdog import Presence
from web import api  # noqa: F401  (loads the web modules in the right order)
from web import api_bench, api_control, api_probe, bench_inbox


class Server:
    def __init__(self):
        self.state = "ready"

    def status(self):
        return {"state": self.state, "key": "m1", "port": 1}


class Inbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = SimpleNamespace(base=Path(self.tmp.name), server=Server())
        self.box = bench_inbox.folder(self.app)
        self.box.mkdir(parents=True)
        self.called = []
        for mod, name in ((api_bench, "start"), (api_probe, "start"), (api_control, "restart")):
            old = getattr(mod, name)
            self.addCleanup(setattr, mod, name, old)
            setattr(mod, name, lambda app, req, _n=f"{mod.__name__}.{name}": self.called.append((_n, req["body"])) or {})
        for state in (api_bench._state, api_probe._state):
            was = dict(state)
            self.addCleanup(lambda s=state, w=was: (s.clear(), s.update(w)))
            state["running"] = False

    def test_busy_keeps_the_app_up(self):
        """12-19 22:21: after an inbox restart no window came back, and the app quit two minutes into the bench."""
        self.assertFalse(bench_inbox.busy(self.app))
        (self.box / "status.json").write_text("{}", encoding="utf-8")
        self.assertFalse(bench_inbox.busy(self.app))
        (self.box / "009-bench.json").write_text("{}", encoding="utf-8")
        self.assertTrue(bench_inbox.busy(self.app))
        (self.box / "009-bench.json").unlink()
        api_bench._state["running"] = True
        self.assertTrue(bench_inbox.busy(self.app))

    def put(self, name, req):
        (self.box / name).write_text(json.dumps(req), encoding="utf-8")

    def test_requests_in_order_and_waiting(self):
        self.assertEqual(bench_inbox.step(self.app), "empty")
        self.assertTrue((self.box / "status.json").is_file())
        self.put("1-bench.json", {"do": "bench", "tests": ["hard"], "mode": "driver"})
        self.put("2-probe.json", {"do": "probe", "set": "x"})
        self.app.server.state = "loading"
        self.assertEqual(bench_inbox.step(self.app), "waiting for the model")
        self.app.server.state = "ready"
        api_bench._state["running"] = True
        self.assertEqual(bench_inbox.step(self.app), "busy")
        api_bench._state["running"] = False
        self.assertEqual(bench_inbox.step(self.app), "bench")
        self.assertEqual(self.called[-1], ("web.api_bench.start", {"do": "bench", "tests": ["hard"], "mode": "driver"}))
        self.assertEqual(json.loads((self.box / "done" / "1-bench.json").read_text())["outcome"], "started")
        self.assertEqual(bench_inbox.step(self.app), "probe")
        status = json.loads((self.box / "status.json").read_text())
        self.assertEqual(status["model"], "ready")
        self.assertEqual(status["waiting"], ["2-probe.json"])          # written before this look took it

    def test_restart_bad_and_unknown(self):
        self.put("1.json", {"do": "restart"})
        self.assertEqual(bench_inbox.step(self.app), "restart")
        self.assertEqual(self.called[-1][0], "web.api_control.restart")
        (self.box / "2.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(bench_inbox.step(self.app), "bad")
        self.put("3.json", {"do": "dance"})
        self.assertEqual(bench_inbox.step(self.app), "unknown")
        self.assertEqual(sorted(p.name for p in (self.box / "done").iterdir()), ["1.json", "2.json", "3.json"])

    def test_refused_start_is_recorded(self):
        def no(app, req):
            raise ValueError("Restart the app first.")
        api_bench.start = no
        self.put("1.json", {"do": "bench"})
        self.assertEqual(bench_inbox.step(self.app), "refused")
        self.assertIn("Restart the app first", json.loads((self.box / "done" / "1.json").read_text())["outcome"])

    def test_no_memories_while_a_bench_runs(self):
        (self.app.base / "settings.json").write_text(json.dumps({"bench_lock": {}}), encoding="utf-8")
        job = SimpleNamespace(file=str(self.app.base / "memory.db"))
        self.assertTrue(promptbuild.bench_running(job))
        self.assertEqual(promptbuild._relevant(job, "anything", ""), [])
        (self.app.base / "settings.json").write_text("{}", encoding="utf-8")
        self.assertFalse(promptbuild.bench_running(job))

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
