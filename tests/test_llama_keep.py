"""Which versions of llama.cpp stay, a saved setting that does not work names itself and what helps, and the tests of both copies take turns (12-27)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import engine, llama_builds, llama_keep, saved_fit, shared_model, updates_switch, which_copy
from tests.test_updates import KEY, Base
from web import api, api_bench, api_llama, api_speed, idle_tests, keep_testing


class Keep(Base):
    def app_build(self, tag):
        exe = self.build(f"llama.cpp-official-{tag}", tag, "official")
        (Path(exe).parent / "build.json").write_text(json.dumps({"tag": tag, "source": "official", "page": "https://github.com/x", "date": "2026-12-01"}))
        return exe

    def tidy(self, **body):
        return api_llama.tidy(self.app, {"body": body})

    def test_the_old_pile_goes_only_with_his_click(self):
        for tag in ("b12000", "b12100", "b12200", "b13100", "b13200"):
            self.app_build(tag)
        engine.keep(self.app, KEY, str(self.root / "runtime" / "llama.cpp-official-b12100" / "llama-server"))
        updates_switch.at_start(self.app, api.ALL_CATALOG)
        self.assertEqual(len(self.folders()), 6)
        old = self.tidy()["old"]
        self.assertEqual([Path(b["folder"]).name for b in old], ["llama.cpp-official-b12000", "llama.cpp-official-b12200"])      # not: usual (b13000), chosen, newest two
        said = self.tidy(folders=[old[0]["folder"], str(self.root / "runtime" / "llama.cpp"), str(self.root / "Models")])
        self.assertIn("b12000", said["text"])
        self.assertEqual(self.folders(), ["llama.cpp", "llama.cpp-official-b12100", "llama.cpp-official-b12200", "llama.cpp-official-b13100", "llama.cpp-official-b13200"])
        self.tidy(keep=1)
        self.assertEqual(len(self.tidy()["old"]), 2)

    def test_his_own_one_only_leaves_the_list(self):
        exe = self.build("llama.cpp-mine", "b11000", "")
        self.assertEqual(self.tidy()["old"], [])
        self.tidy(hide=exe)
        self.assertNotIn(exe, [b["exe"] for b in llama_builds.installed(self.root, self.app.server_path())])
        self.assertTrue(Path(exe).is_file())
        self.tidy(back=exe)
        self.assertIn(exe, [b["exe"] for b in llama_builds.installed(self.root, self.app.server_path())])
        with self.assertRaises(ValueError):
            self.tidy(hide=self.app.server_path())

    def test_a_setting_that_does_not_work(self):
        exe = self.build("llama.cpp-unsloth-u", "b13001", "unsloth", names=("--poll ", "--pull "))
        self.app.model_config.set_value("custom", KEY, "--pull 50 --threads 4")
        got = saved_fit.view(self.app, api.ALL_CATALOG)
        r = got["rows"][0]
        self.assertEqual((len(got["rows"]), got["saved"], r["id"], r["use"]["exe"]), (1, [], ["--pull", "50"], exe), got)
        self.assertIn("official b13000 does not have --pull", r["why"])
        self.assertIn("Unsloth", r["runs"])
        self.tidy(fit=False)
        got = saved_fit.view(self.app, api.ALL_CATALOG)
        self.assertEqual((len(got["saved"]), got["fit"], got["rows"][0]["runs"]), (1, False, ""))
        used, why = engine.choose(self.app, KEY, ["--pull", "50"])
        self.assertEqual(used, self.app.server_path())
        self.assertIn("choose it for this model", why)
        engine.keep(self.app, KEY, exe)                                    # his button
        self.assertEqual(saved_fit.view(self.app, api.ALL_CATALOG)["rows"], [])
        engine.keep(self.app, KEY, "")
        saved_fit.drop(self.app, api.ALL_CATALOG, "custom", KEY, ["--pull", "50"])
        self.assertEqual(self.app.model_config.get_value("custom", KEY), "--threads 4")
        with self.assertRaises(ValueError):
            saved_fit.drop(self.app, api.ALL_CATALOG, "custom", KEY, ["--pull", "50"])


class Turns(unittest.TestCase):
    def test_the_workshop_parks_its_test_first(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        his, shop = Path(tmp.name) / "his", Path(tmp.name) / "shop"
        for b in (his, shop):
            (b / "logs").mkdir(parents=True)
        server = NS(status=lambda: {"state": "ready", "key": "a"})
        way = NS(load=lambda: {"agent": {"idle.when": "away", "idle.busy": 100}})
        his, shop = NS(base=his, server=server, settings=way), NS(base=shop, server=server, settings=way)
        bench, begun = {"running": False, "stop": False}, []

        def start(app, req):
            bench.update(running=True, stop=False)
            begun.append(req["body"]["only"][0])
            (app.base / "r").mkdir(exist_ok=True)
            return {"started": str(app.base / "r")}
        other = lambda app, where=None: {"tests": getattr(his, "idle_tests", False)} if app is shop else {"at": 1, "testing": getattr(shop, "testing", False)}      # noqa: E731
        for p in (mock.patch.object(which_copy, "workshop", lambda b: b == shop.base), mock.patch.object(shared_model, "other", other), mock.patch.dict(shared_model._last, on=True), mock.patch.object(api_bench, "_state", bench),
                  mock.patch.object(api_bench, "start", start), mock.patch.object(api_speed, "busy", lambda a: False), mock.patch.dict(keep_testing._last, his=0.0, mine=None, parked=False), mock.patch("core.awake.nudge", lambda: None),
                  mock.patch.dict(idle_tests._now, doing=None, home=None, asked=False), mock.patch.object(idle_tests, "on", lambda a: True), mock.patch("web.race_run.step", lambda a, m: ""), mock.patch.object(idle_tests, "busy", lambda a: self.why), mock.patch.object(idle_tests, "missing", lambda a: [("b", "chat", "x")]),
                  mock.patch.object(idle_tests, "_begin", lambda a, *t: idle_tests._now.update(home="a") or "began"), mock.patch.object(idle_tests, "_go_home", lambda a: idle_tests._now.update(home=None)), mock.patch.object(idle_tests.other_backend, "on", lambda b: False)):
            p.start()
            self.addCleanup(p.stop)
        self.why = ""
        keep_testing._store(shop).update(on=True)
        self.assertIn("started", keep_testing.step(shop))
        # in the real app the two copies are two programs; here one bench stands for the workshop's
        self.assertEqual(idle_tests.step(his), "waits for the workshop")
        self.assertEqual(keep_testing.step(shop), "gives way")
        self.assertTrue(bench["stop"])
        self.assertEqual(idle_tests.step(his), "waits for the workshop")          # not before the test has ended
        bench["running"] = False
        self.assertEqual(keep_testing.step(shop), "his copy tests")
        self.assertEqual(idle_tests.step(his), "began")
        self.assertEqual(keep_testing.step(shop), "his copy tests")
        self.why = "you are here"
        idle_tests.step(his)
        self.assertFalse(his.idle_tests)
        self.assertIn("started", keep_testing.step(shop))
        self.assertEqual(begun[0], begun[1])                                       # the parked one goes on


if __name__ == "__main__":
    unittest.main()
