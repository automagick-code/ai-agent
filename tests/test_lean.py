"""The memory-saving start (core/lean.py), what the speed test leaves alone, and when tests may run by themselves (core/quiet.py)."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import catalog, flagcheck, lean, quiet
from core.model_config import ModelConfig
from core.speed import apply, planner, verdict
from core.speed.table import Table
from core.store import JsonStore

SPECS = flagcheck.parse((Path(__file__).resolve().parent.parent / "catalog" / "llama-help.txt").read_text(encoding="utf-8"))
ENTRIES = catalog.settings(catalog.load())
HIS = "--fit off --fit-target 614 --gpu-layers all --moe-cache-mib 1280 --moe-cache-cpu-share 0.8 --n-cpu-moe 36".split()      # Qwen4 on his PC, 12-29


class Start(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.app = NS(base=self.base, settings=JsonStore(self.base / "settings.json", {}), model_config=ModelConfig(self.base / "m.json"))
        (self.base / "q.gguf").write_bytes(b"GGUF....blk.0.x per_layer_token_embd.weight")
        (self.base / "o.gguf").write_bytes(b"GGUF....blk.0.x")

    def flags(self, args=(), name="q", moe=True, specs=SPECS):
        return lean.flags(self.app, {"info": {"moe": moe}}, {"key": "a::Q", "path": str(self.base / f"{name}.gguf")}, specs, list(args))

    def test_nobody_chose_anything(self):
        self.assertEqual(self.flags(), {"--load-mode": "mmap", "--lazy-mode": "on", "--override-tensor": "per_layer_token_embd=CPU", "--moe-cache-fit": None})
        self.assertEqual(self.flags(name="o"), {"--load-mode": "mmap", "--moe-cache-fit": None})
        self.assertEqual(self.flags(name="o", moe=False), {})                       # dense: llama.cpp's own auto fit

    def test_what_he_placed_by_hand_stays_and_the_table_is_still_on_the_disk(self):
        got = self.flags(HIS)
        self.assertNotIn("--moe-cache-fit", got)
        self.assertEqual(got["--load-mode"], "mmap")
        self.assertEqual(got["--lazy-mode"], "on")
        for one in ("-ncmoe 3", "-ngl 20", "--cpu-moe", "-ot .ffn_.*_exps.=CPU"):
            self.assertNotIn("--moe-cache-fit", self.flags(one.split()), one)
        self.assertIn("--moe-cache-fit", self.flags("--fit on --fit-target 614 --ubatch-size 2048".split()))

    def test_his_own_way_of_reading_counts(self):
        self.assertNotIn("--load-mode", self.flags(["-lm", "none"]))
        self.assertNotIn("--lazy-mode", self.flags(["--load-mode", "none"]))
        self.assertNotIn("--override-tensor", self.flags(["-ot", "x=CPU"]))

    def test_an_older_program_gets_nothing_it_does_not_know(self):
        self.assertEqual(self.flags(specs={}), {})
        old = {k: v for k, v in SPECS.items() if k != "--moe-cache-fit"}
        self.assertNotIn("--moe-cache-fit", self.flags(specs=old))

    def test_switched_off_and_given_up(self):
        lean.give_up(self.app, "a::Q")
        self.assertNotIn("--moe-cache-fit", self.flags())
        lean.again(self.app, "a::Q")
        self.assertIn("--moe-cache-fit", self.flags())
        self.app.settings.update(agent={"models.lean": False})
        self.assertEqual(self.flags(), {})

    def test_the_speed_test_leaves_the_disk_settings_alone(self):
        mc = self.app.model_config
        mc.set_value("quants", "a::Q", {"load_mode": "mmap", "lazy_mode": "on", "override_tensor": "per_layer_token_embd=CPU", "gpu_layers": "all"})
        mc.set_value("custom", "a::Q", "--n-cpu-moe 36 --chat-template chatml")
        apply.use(mc, ENTRIES, SPECS, "a::Q", {"--ubatch-size": "2048"}, None, None)
        self.assertEqual(mc._data()["quants"]["a::Q"], {"load_mode": "mmap", "lazy_mode": "on", "override_tensor": "per_layer_token_embd=CPU", "ubatch_size": 2048})
        self.assertEqual(mc.get_value("custom", "a::Q"), "--chat-template chatml")
        mc.set_value("custom", "a::Q", "--load-mode mmap --lazy-mode on --override-tensor per_layer_token_embd=CPU --n-cpu-moe 36")      # as he typed it
        apply.use(mc, ENTRIES, SPECS, "a::Q", {}, None, None)
        self.assertEqual(mc.get_value("custom", "a::Q"), "--load-mode mmap --lazy-mode on --override-tensor per_layer_token_embd=CPU")
        apply.use(mc, ENTRIES, SPECS, "a::Q", {"--moe-cache-fit": None}, None, None)
        self.assertIs(mc._data()["quants"]["a::Q"]["moe_cache_fit"], True)

    def test_back_to_the_start(self):
        mc = self.app.model_config
        mc.set_value("quants", "a::Q", {"fit": "off", "gpu_layers": "all", "moe_cache_mib": 1280, "ubatch_size": 2048, "spec_type": "draft-mtp", "temp": 1.0})
        mc.set_value("custom", "a::Q", "--n-cpu-moe 36")
        apply.fresh(mc, ENTRIES, SPECS, "a::Q")
        self.assertEqual(mc._data()["quants"]["a::Q"], {"ubatch_size": 2048, "spec_type": "draft-mtp", "temp": 1.0})
        self.assertIsNone(mc.get_value("custom", "a::Q"))

    def test_old_results_no_longer_count(self):
        t = Table(self.base / "s.sqlite")
        old, new = t.new("a::Q", "", "", "quick", "b", {}), t.new("a::Q", "", "", "quick", "b", {"rules": 2})
        for sid in (old, new):
            t.save(sid, state="done")
        self.assertEqual(t.outdated(2), 1)
        self.assertEqual((t.session(old)["state"], t.session(new)["state"]), ("old", "done"))


class Plan(unittest.TestCase):
    def plan(self, speed, ram=lambda c: 5, **facts):
        ran = []

        def run(config, label, kind="run"):
            ran.append(dict(config))
            t = speed(config)
            return {"ok": bool(t), "turn": t, "noise": .01, "ram": ram(config), "why": "" if t else "no"}
        f = {"moe": True, "lean": True, "layers": 40, "size_mib": 20000, "vram_total": 12288, "logical": 8, "current": {}, "spec_choices": [], "start": {"--moe-cache-fit": None}, **facts}
        return planner.Plan(f, run, lambda c, label: {"ok": True, "used": 5000, "total": 12288}).go(), ran

    def test_it_starts_from_the_saving_settings_and_tunes(self):
        out, ran = self.plan(lambda c: 8.0 if c.get("--ubatch-size") == "2048" else 10.0)
        self.assertEqual(ran[0], {"--moe-cache-fit": None})
        self.assertEqual(out["best"], {"--moe-cache-fit": None, "--ubatch-size": "2048", "--batch-size": "2048"})
        self.assertFalse([c for c in ran if "--load-mode" in c or "--n-cpu-moe" in c])

    def test_nothing_better_means_the_start(self):
        self.assertEqual(self.plan(lambda c: 10.0)[0]["best"], {})

    def test_fast_but_hungry_is_not_kept(self):
        out, _ = self.plan(lambda c: 5.0 if c.get("--ubatch-size") == "2048" else 10.0, ram=lambda c: 20 if c.get("--ubatch-size") == "2048" else 5)
        self.assertEqual(out["best"], {})
        self.assertIn("15.0 GB more main memory", " ".join(out["notes"]))

    def test_a_bit_more_memory_has_to_be_worth_it(self):
        for turn, kept in ((9.0, False), (7.0, True)):
            out, _ = self.plan(lambda c: turn if c.get("--ubatch-size") == "2048" else 10.0, ram=lambda c: 6 if c.get("--ubatch-size") == "2048" else 5)
            self.assertEqual(bool(out["best"]), kept, turn)

    def test_the_start_does_not_load(self):
        out, ran = self.plan(lambda c: 0 if "--moe-cache-fit" in c else 8.0 if "--ubatch-size" in c else 10.0)
        self.assertEqual(ran[1], {})
        self.assertNotIn("--moe-cache-fit", out["best"])

    def test_the_floor(self):
        for write, word in ((25, "over your limit"), (8, "under your limit")):
            best = {"ok": True, "write": write, "ctx": 4096, "place": {"gpu_mib": 9000, "ram_mib": 2000, "all_on_gpu": False}}
            self.assertIn(word, " ".join(verdict.advice({"floor": 20, "kv": "q8_0"}, {"best_result": best, "base_result": best, "best": {}})))


class Quiet(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(quiet._load, at=0.0, skip=0))

    def test_another_program_keeps_the_pc_busy(self):
        app, load = NS(settings=NS(load=lambda: {})), {"cpu": 5, "gpu": {"load": 3}}
        quiet.look(app, False, lambda: load)
        self.assertEqual(quiet.why_not(app, 0, 1e9), "")
        load["cpu"] = 80
        quiet.look(app, True, lambda: load)                    # that is the test itself, and its end in the two looks after it
        quiet.look(app, False, lambda: load)
        quiet.look(app, False, lambda: load)
        self.assertEqual(quiet.why_not(app, 0, 1e9), "")
        quiet.look(app, False, lambda: load)
        self.assertIn("busy", quiet.why_not(app, 0, 1e9))
        quiet._load["at"] -= quiet.CALM
        self.assertEqual(quiet.why_not(app, 0, 1e9), "")
        app.settings = NS(load=lambda: {"agent": {"idle.busy": 100}})
        quiet.look(app, False, lambda: load)
        self.assertEqual(quiet.why_not(app, 0, 1e9), "")

    def test_by_day_too_unless_he_wants_the_night(self):
        from core.options import Options
        self.assertTrue(quiet.in_hours(Options({}), time.mktime((2026, 12, 29, 12, 0, 0, 0, 0, -1))))

    def test_night_goes_over_midnight(self):
        at = lambda h: time.mktime((2026, 12, 29, h, 30, 0, 0, 0, -1))
        opt = {"idle.when": "night", "idle.from": 23, "idle.to": 7}.get
        self.assertEqual([h for h in range(24) if quiet.in_hours(opt, at(h))], [0, 1, 2, 3, 4, 5, 6, 23])
        self.assertTrue(quiet.in_hours({"idle.when": "away"}.get, at(12)))

    def test_he_is_here(self):
        app = NS(settings=NS(load=lambda: {"agent": {"idle.when": "away"}}))
        self.assertEqual(quiet.why_not(app, 0, 3), "you are here")
        self.assertEqual(quiet.why_not(app, time.time() - 60, 1e9), "you are here")
        self.assertEqual(quiet.why_not(app, 0, 1e9), "")
        with mock.patch.object(quiet, "in_hours", lambda o: False):
            app.settings = NS(load=lambda: {})
            self.assertIn("not night", quiet.why_not(app, 0, 1e9))


class SlowPlanner(unittest.TestCase):
    """A slow model may stay for planning, but it has to be worth it."""
    def judged(self, right, speed):
        from core import race, timers
        from web import race_run
        put, c = {}, {"better": [{"role": "Planning", "right": right, "was": 70, "than": "a", "minutes": 30, "minutes_was": 5, "tests": 4}], "worse": [], "same": [], "left": [], "faster": .1, "keep": True}
        with mock.patch.object(race, "compare", lambda *a: c), mock.patch.object(race, "put", lambda b, repo, **k: put.update(k)), mock.patch.object(race_run, "speeds", lambda a: {"n::Q": speed}), mock.patch.object(race_run, "his", lambda a: []), \
                mock.patch.object(race_run, "_label", lambda a, k: k), mock.patch.object(race_run, "_away", lambda a, r: ""), mock.patch.object(timers, "tell", lambda *a: None):
            app = NS(base="x", settings=NS(load=lambda: {}))
            return race_run.judge(app, {"key": "n::Q", "repo": "n", "slow": True}), put["report"]

    def test_worth_it(self):
        self.assertEqual(self.judged(85, 3)[0], "it stays")
        for right, speed, why in ((76, 3, "only 6 points better"), (90, 1.2, "1.2 tokens per second")):
            said, report = self.judged(right, speed)
            self.assertEqual(said, "it goes again")
            self.assertIn(why, report)


if __name__ == "__main__":
    unittest.main()
