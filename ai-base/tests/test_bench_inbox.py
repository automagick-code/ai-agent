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


class ForgetMemories(unittest.TestCase):
    """12-20 user: delete the old memories (bench notes, stale rules), keep a few, through the app itself."""
    def test_keeps_only_the_listed_and_rewrites(self):
        from agent_memory import db
        from core import memo
        base = Path(tempfile.mkdtemp())
        memo.open_db(base)
        with db.conn() as c:
            for i in range(1, 6):
                c.execute("INSERT INTO memories (id, kind, key, value, status, supersedes) VALUES (?, 'lesson', ?, ?, 'archived', ?)",
                          (i, f"k{i}", f"v{i}", i - 1 if i > 1 else None))
        said = bench_inbox.forget_memories(SimpleNamespace(base=base), {"keep": [2, 4], "update": {"2": "new text"}})
        self.assertIn("5 -> 2", said)
        with db.conn() as c:
            rows = {r["id"]: dict(r) for r in c.execute("SELECT id, value, status FROM memories")}
        self.assertEqual(set(rows), {2, 4})
        self.assertEqual(rows[2]["value"], "new text")
        self.assertEqual(rows[4]["status"], "active")


class Task(Inbox):
    """12-20: {"do": "task"} = a REAL task for the model, one chat, reported in logs/tasks/<time>_<name>/."""

    def test_task_request_is_started_and_refusals_are_kept(self):
        seen = []
        old = api_bench.start_task
        self.addCleanup(setattr, api_bench, "start_task", old)
        api_bench.start_task = lambda app, req: seen.append(req) or {"started": "logs/tasks/x"}
        self.put("1-task.json", {"do": "task", "name": "hwmon", "message": "build it"})
        self.app.server.state = "loading"
        self.assertEqual(bench_inbox.step(self.app), "waiting for the model")
        self.app.server.state = "ready"
        self.assertEqual(bench_inbox.step(self.app), "task")
        self.assertEqual(seen[-1]["name"], "hwmon")
        self.assertIn("started: logs/tasks/x", (self.box / "done" / "1-task.json").read_text())

        def no(app, req):
            raise ValueError("A task needs a message.")
        api_bench.start_task = no
        self.put("2-task.json", {"do": "task"})
        self.assertEqual(bench_inbox.step(self.app), "refused")
        self.assertIn("needs a message", (self.box / "done" / "2-task.json").read_text())

    def test_start_task_runs_one_chat_locked_and_reports(self):
        import time as _t
        from tasks import bench as b
        calls = []
        patches = {(api_bench, "_one"): lambda app, chat, msg, minutes, then: calls.append(("one", msg, list(then), minutes)) or ("done text", False),
                   (b, "stale"): lambda loaded: "",
                   (b, "lock_in"): lambda: calls.append("lock"),
                   (b, "unlock"): lambda: calls.append("unlock"),
                   (b, "score"): lambda test, mode, rnd, chat, text, late, t0, out: calls.append(("score", test, test in b.TESTS))}
        for (mod, name), fn in patches.items():
            self.addCleanup(setattr, mod, name, getattr(mod, name))
            setattr(mod, name, fn)
        with self.assertRaises(ValueError):
            api_bench.start_task(self.app, {"name": "x", "message": "  "})
        got = api_bench.start_task(self.app, {"name": "hw mon!", "message": "build it", "then": ["yes"], "minutes": 1})
        for _ in range(100):
            if not api_bench._state["running"]:
                break
            _t.sleep(0.05)
        out = Path(got["started"])
        self.assertTrue(out.name.endswith("_hw_mon_"))
        self.assertEqual(calls[0], "lock")
        self.assertEqual(calls[1], ("one", "build it", ["yes"], 5.0))          # at least 5 minutes
        self.assertEqual(calls[2], ("score", "task_hw_mon_", True))
        self.assertEqual(calls[3], "unlock")
        self.assertEqual((out / "answer.md").read_text(encoding="utf-8"), "done text")
        self.assertNotIn("task_hw_mon_", b.TESTS)
        self.assertFalse(api_bench._state["running"])


class TaskFilesKept(unittest.TestCase):
    def test_the_tasks_folder_is_copied_into_its_log(self):
        """12-21: the bench wipes the playground, so a real task's folder is copied to logs/tasks/<run>/files at its end."""
        from tasks import bench as b
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            play = t / "play"
            (play / "real" / "x" / "__pycache__").mkdir(parents=True)
            (play / "real" / "x" / "a.py").write_text("x")
            old = b.PLAY
            self.addCleanup(setattr, b, "PLAY", old)
            b.PLAY = play
            out = t / "out"
            out.mkdir()
            api_bench._keep_files(f"In {play / 'real' / 'x'}, build it.", out)
            self.assertTrue((out / "files" / "a.py").is_file())
            self.assertFalse((out / "files" / "__pycache__").exists())


class HardStop(unittest.TestCase):
    def test_a_run_past_its_time_and_grace_is_closed(self):
        """12-21 task logtimes2: the time limit only sent the message "stop"; the job went on 30 min past its 60."""
        from web import api_agent, api_chat
        closed, said = [], []

        def forever(app, port, messages, x, chat):
            try:
                while True:
                    yield {"type": "content", "text": "."}
            finally:
                closed.append(True)
        patches = {(api_agent, "run"): forever, (api_chat, "ensure_proxy"): lambda app: 1,
                   (api_bench.steer, "add"): lambda chat, text: said.append(text) or True, (api_bench, "GRACE"): 0}
        for (mod, name), fn in patches.items():
            self.addCleanup(setattr, mod, name, getattr(mod, name))
            setattr(mod, name, fn)
        text, late = api_bench._turn(SimpleNamespace(server=Server()), "c1", [{"role": "user", "content": "x"}], 0)
        self.assertTrue(late)
        self.assertEqual(said, ["stop"])
        self.assertEqual(closed, [True])
        self.assertIn("stopped by the app", text)


class StopWhileBusy(Inbox):
    def test_a_stop_request_is_taken_while_a_run_goes_on(self):
        api_bench._state["running"] = True
        self.addCleanup(api_bench._state.update, {"running": False, "stop": False})
        self.put("1-bench.json", {"do": "bench", "tests": ["hard"]})
        self.put("2-stop.json", {"do": "stop"})
        self.assertEqual(bench_inbox.step(self.app), "stop")
        self.assertTrue(api_bench._state["stop"])
        self.assertIn("stopping the run", (self.box / "done" / "2-stop.json").read_text())
        self.assertTrue((self.box / "1-bench.json").is_file())          # the rest waits as before
        self.assertEqual(bench_inbox.step(self.app), "busy")
