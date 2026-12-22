"""The bench inside the app (Tools > Bench): runs a test through the same code as a chat, scores it, writes the summary."""
import json
import time
import unittest
from unittest import mock

from core import agent_loop, closing, usage
from tasks import bench
from tests.test_driver import Drive
from web import api as _api  # noqa: F401  (loads the web modules in order)
from web import api_bench


class Bench(Drive):
    def test_one_run_is_scored(self):
        script = iter([[("read_file", {"path": self.p("shelf", "store.py")})], [self.found()], self.fixes(), [("done", {"answer": "Fixed."})],
                       "Bug 1: ISBN X. Bug 2: remove KeyError. Bug 3: case. Bug 4: by_year sort."] + ["stop."] * 5)

        def turn(port, body, calls):
            step = next(script)
            if isinstance(step, str):
                yield {"type": "content", "text": step}
            else:
                for i, (name, args) in enumerate(step):
                    calls[i] = {"id": f"b{i}{time.time()}", "name": name, "arguments": json.dumps(args)}

        out = self.root / "bench"
        out.mkdir()
        tests = {"fix_keep": dict(bench.TESTS["fix_keep"], message=self.job(""))}
        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000), \
                mock.patch.object(closing, "asker", lambda port: self.ask), mock.patch.object(bench, "TESTS", tests), \
                mock.patch.object(bench, "BASE", self.base), mock.patch.object(bench, "PLAY", self.play), mock.patch.object(bench, "reset", lambda mode: None), \
                mock.patch.object(self.app.server, "status", lambda: {"state": "ready", "port": 1}), \
                mock.patch("web.api_chat.ensure_proxy", lambda app: 1):
            api_bench._loop(self.app, bench, ["fix_keep"], ["driver"], 1, 5, out)
        row = json.loads((out / "results.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(row["checks"], {"fixed": True, "tests_untouched": True, "passes_at_end": True, "bugs_named": True})
        self.assertIn("fix_keep / driver: 1 runs, all checks passed in 1", (out / "summary.md").read_text(encoding="utf-8"))
        self.assertFalse(api_bench._state["running"])


for _name in [n for n in dir(Drive) if n.startswith("test_") and n not in Bench.__dict__]:
    setattr(Bench, _name, None)

if __name__ == "__main__":
    unittest.main()


class Confusion(unittest.TestCase):
    """12-20: the user can't watch runs; the summary counts confused moments from the thinking."""
    def test_kinds(self):
        from tasks import bench
        got = bench.confusion({1: "Wait, the message says Not kept yet. This is confusing.",
                               2: "Likely day/month confusion in the date. I already have the cause, but let me verify once more.",
                               3: "Fine."})
        self.assertEqual(got["confused"]["n"], 1)
        self.assertIn("app_conflict", got)
        self.assertEqual(got["second_guess"]["n"], 1)
        lines = bench.confusion_report([{"test": "t", "report": "runs/t.md", "confusion": got, "flags": {"refusals": 1}}])
        self.assertTrue(any("| t | 1 |" in l for l in lines))
        self.assertTrue(any("This is confusing" in l for l in lines))
