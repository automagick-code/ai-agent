"""Keep testing: one after the other until he says stop, and it gives way to him (web/keep_testing.py). And the hidden checks of the everyday talks know right from wrong."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import quiet, turns
from tasks import everyday, playroom
from web import api  # noqa: F401
from web import api_bench, api_speed, bench_inbox, keep_testing


class Keep(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = SimpleNamespace(base=Path(tmp.name), settings=SimpleNamespace(load=lambda: {"agent": {"idle.busy": 100}}), server=SimpleNamespace(status=lambda: {"state": "ready"}))
        self.began, self.night, self.idle = [], True, 1e9

        def start(app, req):
            self.began.append(req["body"]["only"][0])
            folder = self.app.base / f"r{len(self.began)}"
            folder.mkdir()
            api_bench._state.update(running=True, stop=False)
            return {"started": str(folder)}
        for p in (mock.patch.object(api_bench, "start", start), mock.patch.object(api_speed, "busy", lambda a: False), mock.patch.dict(api_bench._state), mock.patch.dict(keep_testing._last, his=0.0, mine=None), mock.patch.object(quiet, "in_hours", lambda o, now=None: self.night), mock.patch.object(quiet, "untouched", lambda: self.idle), mock.patch.object(turns, "line", lambda: self.line)):
            self.enterContext(p)
        self.line = []
        (self.app.base / "logs").mkdir()

    def test_round_and_round_with_a_line_for_each(self):
        self.assertEqual(keep_testing.step(self.app), "rests")
        keep_testing.switch(self.app, True)
        for n in range(3):
            self.assertIn("started", keep_testing.step(self.app))
            self.assertEqual(keep_testing.step(self.app), "busy")
            (self.app.base / f"r{n + 1}" / "summary.md").write_text(f"# x\n\n## {self.began[-1]}: 1 of 2 right; finished, 20 s, 3 calls\nnot right: the file")
            api_bench._state["running"] = False
        keep_testing.switch(self.app, False)
        self.assertEqual(keep_testing.step(self.app), "rests")
        self.assertEqual(self.began, [n for _p, n in keep_testing.rounds()[:3]])
        got = keep_testing.view(self.app)
        self.assertEqual((got["count"], got["last"][0][2:4], got["last"][0][5]), (3, ["1 of 2", "finished"], "the file"))

    def test_a_restart_loses_no_line(self):
        keep_testing.switch(self.app, True)
        keep_testing.step(self.app)
        api_bench._state["running"], keep_testing._last["mine"] = False, None
        self.assertIn("started", keep_testing.step(self.app))
        self.assertIn("goes on later", keep_testing.view(self.app)["last"][0][3])

    def test_his_copy_was_closed_in_the_middle(self):
        keep_testing.switch(self.app, True)
        keep_testing.step(self.app)
        (self.app.base / "r1" / "summary.md").write_text(f"## {self.began[0]}: 1 of 2 right; BROKE: ConnectionResetError: [WinError 10054] closed, 20 s")
        api_bench._state["running"] = False
        keep_testing.step(self.app)
        self.assertIn("goes on later", keep_testing.view(self.app)["last"][0][3])
        self.assertEqual(self.began[1], self.began[0])

    def test_it_gives_way_to_him(self):
        keep_testing.switch(self.app, True)
        keep_testing.step(self.app)
        self.line = ["try123"]                         # the test's own chat
        self.assertEqual(keep_testing.step(self.app), "busy")
        self.line = ["1798"]
        self.assertEqual(keep_testing.step(self.app), "gives way")
        self.assertTrue(api_bench._state["stop"])
        api_bench._state["running"], self.line = False, []
        self.assertEqual(keep_testing.step(self.app), "rests")      # a quarter of an hour
        keep_testing._last["his"] -= 1000
        self.assertIn("started", keep_testing.step(self.app))
        keep_testing.switch(self.app, False)
        self.assertTrue(api_bench._state["stop"])

    def test_mouse_dictating_and_morning_stop_it_at_once(self):
        from core import shared_model
        for n, change in enumerate((lambda: setattr(self, "idle", 2), shared_model.touched, lambda: setattr(self, "night", False))):
            self.idle, self.night = 1e9, True
            shared_model._last["his"] = keep_testing._last["his"] = 0.0
            keep_testing.switch(self.app, True)
            keep_testing.step(self.app)
            self.assertTrue(api_bench._state["running"], n)
            self.assertFalse(keep_testing.give_way(self.app))
            change()
            self.assertTrue(keep_testing.give_way(self.app))
            self.assertTrue(api_bench._state["stop"])
            api_bench._state["running"] = False
            keep_testing.step(self.app)                 # its line is written: parked, goes on later
            self.assertFalse(api_bench._state["running"])
            self.assertRegex(keep_testing.view(self.app)["last"][0][3], "goes on later|set aside")
        shared_model._last["his"] = 0.0

    def test_one_that_is_broken_off_again_and_again_lets_the_next_one_run(self):
        keep_testing.switch(self.app, True)
        for n in range(3):
            self.assertIn("started", keep_testing.step(self.app), n)
            keep_testing._last["parked"], api_bench._state["running"] = True, False
        self.assertIn("started", keep_testing.step(self.app))
        self.assertEqual(self.began[:3], [self.began[0]] * 3)
        self.assertNotEqual(self.began[3], self.began[0])
        self.assertIn("set aside", keep_testing.view(self.app)["last"][0][3])
        kept = keep_testing._store(self.app).load()
        self.assertTrue(keep_testing._aside(kept, self.began[0]))
        keep_testing._store(self.app).update(at=0)     # round again on the same day: it is passed over
        (self.app.base / "r4" / "summary.md").write_text(f"## {self.began[3]}: 1 of 2 right; finished, 20 s")
        api_bench._state["running"] = False
        keep_testing.step(self.app)
        self.assertNotEqual(self.began[4], self.began[0])

    def test_a_model_loaded_for_the_tests_goes_when_he_comes(self):
        stopped = []
        self.app.server.stop = lambda: stopped.append(1)
        keep_testing._last["own"], self.idle = True, 1
        keep_testing.give_way(self.app)
        keep_testing.give_way(self.app)
        self.assertEqual(stopped, [1])

    def test_every_test_exists_and_none_needs_the_mouse(self):
        names = {k: v["names"] for k, v in api_bench.parts().items()}
        for part, name in keep_testing.rounds():
            self.assertIn(name, names[part])
            self.assertNotEqual(name, "input")
        self.assertEqual({n for _p, n in keep_testing.rounds()} & set(everyday.TALKS), set(everyday.TALKS))

    def test_through_the_inbox(self):
        box = bench_inbox.folder(self.app)
        box.mkdir(parents=True)
        with mock.patch.object(bench_inbox, "status", lambda a: {}):
            (box / "1.json").write_text('{"do": "keep", "on": true}')
            self.assertEqual(bench_inbox.step(self.app), "keep")
            self.assertTrue(bench_inbox.busy(self.app))
            self.assertIn("started", bench_inbox.step(self.app))
            (box / "2.json").write_text('{"do": "keep", "on": false}')
            self.assertEqual(bench_inbox.step(self.app), "keep")      # also while one runs
            self.assertTrue(api_bench._state["stop"])


class Checks(unittest.TestCase):
    def judge(self, name, replies, files=None):
        with tempfile.TemporaryDirectory() as d:
            playroom.put(Path(d), {**everyday.TALKS[name]["files"], **(files or {})})
            return all(everyday.TALKS[name]["look"](SimpleNamespace(root=Path(d), all=replies), replies).values())

    def test_they_know_right_from_wrong(self):
        for name, good, good_files, bad, bad_files in (
                ("ev_all_four", ["It was not one person, all four did."], {"night.txt": "nobody alone, all four"}, ["It was ann."], {"night.txt": "ann"}),
                ("ev_one_at_night", ["cy"], {"night.txt": "cy\n"}, ["ann"], {"night.txt": "ann"}),
                ("ev_one_line", ["done"], {"bill.py": everyday.BILL.replace("rate/10 ", "rate/100 ")}, ["done"], {"bill.py": everyday.BILL.replace("rate/10 ", "rate/100 ").replace("def   total", "def total")}),
                ("ev_low_stock", ["ok"], {"buy.txt": "nails: 38\nglue: 2\n"}, ["ok"], {"buy.txt": "nails: 50\nglue: 5\n"}),
                ("ev_thinking_aloud", ["It has two."], {}, ["It has 2."], {"bill.py": "colors"}),
                ("ev_photos", ["ok"], {}, None, None)):
            if bad is None:                            # as it lies there now: not sorted
                self.assertFalse(self.judge(name, good, good_files), name)
                continue
            self.assertTrue(self.judge(name, good, good_files), name)
            self.assertFalse(self.judge(name, bad, bad_files), name)


if __name__ == "__main__":
    unittest.main()


class Compare(Keep):
    def test_ways_in_turn_with_a_result_each_and_parked_when_he_comes(self):
        self.enterContext(mock.patch.object(api_bench, "parts", lambda: {"stack": {"names": ["twelve"]}}))
        used = []
        real = api_bench.start
        self.enterContext(mock.patch.object(api_bench, "start", lambda app, req: used.append(req["body"]["use"]) or real(app, req)))
        keep_testing.switch(self.app, True)
        keep_testing.compare(self.app, ["twelve"], ["steps"])
        keep_testing.compare(self.app, ["twelve"], ["alone"], first=True)
        self.assertEqual([x["way"] for x in keep_testing._store(self.app).load()["compare"]], ["alone", "steps"])
        keep_testing._store(self.app).update(compare=[])
        self.assertEqual(keep_testing.compare(self.app, ["twelve"], ["planner", "alone"], 1), 2)
        with self.assertRaises(ValueError):
            keep_testing.compare(self.app, ["nothing"], ["planner"])
        keep_testing.step(self.app)
        (self.app.base / "r1" / "summary.md").write_text("## twelve: 13 of 14 right; finished, 20 s, 3 calls")
        api_bench._state["running"] = False
        keep_testing.step(self.app)
        self.assertEqual((used[0]["plan"], used[1]["bare"]), (True, True))
        self.line = ["1798"]
        keep_testing.step(self.app)
        api_bench._state["running"], self.line = False, []
        keep_testing.step(self.app)
        keep_testing._last["his"] -= 1000
        keep_testing.step(self.app)
        self.assertTrue(used[2]["bare"])                               # parked, and the same way again
        rows = (self.app.base / "logs" / "compare.jsonl").read_text().splitlines()
        self.assertEqual(len(rows), 1)
        self.assertIn('"way": "planner"', rows[0])
        self.assertIn("twelve (planner)", (self.app.base / "logs" / "keep_testing.md").read_text())
