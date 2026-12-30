"""The speed test (core/speed): the plan by itself with made-up answers, then whole runs against tests/fake_speed.py."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import catalog, flagcheck, gpu
from core.app import App
from core.speed import apply, breakeven, measure, planner, report, spec, verdict
from core.speed.session import Tuner
from tests.helpers import make_gguf

HELP = Path(__file__).resolve().parent.parent / "catalog" / "llama-help.txt"
SPECS = flagcheck.parse(HELP.read_text(encoding="utf-8"))
ENTRIES = catalog.settings(catalog.load())
FAKE = [sys.executable, str(Path(__file__).with_name("fake_speed.py"))]


def card(total, used):
    return lambda n: {"ok": used(n) <= total, "kind": "oom", "used": used(n) if used(n) <= total else None, "total": total}


class LowestFit(unittest.TestCase):
    def find(self, used, start, per=500, layers=40, total=12000):
        asked = []

        def probe(config, _label):
            asked.append(int(config["--n-cpu-moe"]))
            return card(total, used)(asked[-1])
        return planner.lowest_fit("--n-cpu-moe", layers, probe, {}, start, per)[0], asked

    def test_finds_the_true_lowest_from_any_start(self):
        used = lambda n: 2000 + (40 - n) * 480
        true = next(n for n in range(41) if 12000 - used(n) >= planner.HEADROOM_MIB)
        for start in range(0, 41, 5):
            for per in (250, 480, 900):
                n, asked = self.find(used, start, per)
                self.assertEqual(n, true, (start, per, asked))
                self.assertLessEqual(len(asked), planner.MAX_PROBES)
                self.assertEqual(len(asked), len(set(asked)), "a split was loaded twice")

    def test_everything_fits_and_nothing_fits(self):
        self.assertEqual(self.find(lambda n: 3000 + (40 - n) * 10, 3)[0], 0)
        self.assertIsNone(self.find(lambda n: 13000 + (40 - n) * 10, 20)[0])

    def test_loaded_but_no_room_left_is_not_a_fit(self):
        self.assertFalse(planner.fits({"ok": True, "used": 12000, "total": 12288}))
        self.assertTrue(planner.fits({"ok": True}))           # no readable card: loading is all we know


def world(speed):
    """run/probe from a function config -> turn seconds (None = fails)."""
    log = []

    def run(config, label, kind="run"):
        log.append((dict(config), kind))
        turn = speed(config)
        return {"ok": True, "turn": turn, "noise": 0.01} if turn else {"ok": False, "kind": "oom", "why": "full"}
    return run, log


FACTS = {"moe": False, "layers": 32, "size_mib": 5000, "vram_total": 12288, "logical": 8, "current": {}, "spec_choices": [("guess", {"--spec-default": None})]}


class Keep(unittest.TestCase):
    def plan(self, speed, **facts):
        run, log = world(speed)
        real = lambda c, label, kind="run": dict(run(c, label, kind), all_on_gpu=True)
        p = planner.Plan({**FACTS, **facts}, real, lambda c, label: {"ok": True}, quick=False)
        return p.go(), log

    def test_a_small_gain_is_not_kept(self):
        out, _ = self.plan(lambda c: 9.7 if c else 10.0)
        self.assertEqual(out["best"], {})
        self.assertEqual(out["gain"], 0.0)

    def test_a_clear_gain_is_kept_and_confirmed(self):
        out, log = self.plan(lambda c: 10.0 / (1.5 if "--spec-default" in c else 1) / (1.2 if c.get("--ubatch-size") == "1024" else 1))
        self.assertEqual(out["best"], {"--ubatch-size": "1024", "--batch-size": "2048", "--spec-default": None})
        self.assertAlmostEqual(out["gain"], 0.8)
        self.assertEqual([k for _c, k in log].count("confirm"), 2)

    def test_a_winner_that_does_not_hold_is_dropped(self):
        seen = {"n": 0}

        def speed(c):
            if "--spec-default" in c:
                seen["n"] += 1
                return 5.0 if seen["n"] == 1 else None
            return 10.0
        out, _ = self.plan(speed)
        self.assertEqual(out["best"], {})
        self.assertIn("second time", " ".join(out["notes"]))

    def test_worse_answers_never_win(self):
        self.assertFalse(planner.better({"ok": True, "turn": 1, "quality_ok": False}, {"ok": True, "turn": 10}))
        self.assertFalse(planner.better({"ok": True, "turn": 1, "overfull": True}, {"ok": True, "turn": 10}))


class BreakEven(unittest.TestCase):
    def test_at_the_needed_rate_nothing_is_gained(self):
        plain = 50.0                                           # 20 ms a token; a round with 2 guesses costs 20 + 2 * 12 ms: needs 60%
        for right, sign in ((0.6, 0), (0.8, 1), (0.4, -1)):
            rounds, drafted = 100, 200
            accepted = int(drafted * right)
            got = breakeven.one({"n": rounds + accepted, "ms": rounds * 44, "drafted": drafted, "accepted": accepted}, plain)
            self.assertAlmostEqual(got["needs"], 0.6, places=3)
            self.assertEqual((got["faster"] > 0.001) - (got["faster"] < -0.001), sign)

    def test_free_guesses_need_nothing_and_no_guesses_say_so(self):
        self.assertEqual(breakeven.one({"n": 200, "ms": 2000, "drafted": 100, "accepted": 100}, 50)["needs"], 0)
        self.assertIsNone(breakeven.one({"n": 200, "ms": 4000, "drafted": 0, "accepted": 0}, 50)["rate"])
        self.assertIsNone(breakeven.one({}, 50))


class SpecFiles(unittest.TestCase):
    def test_a_draft_file_only_when_the_type_needs_one(self):
        helpers = ["C:\\m\\mtp-x.gguf", "C:\\m\\dflash-x.gguf"]
        self.assertNotIn("--spec-draft-model", spec.flags("ngram-mod", False, helpers))
        self.assertNotIn("--spec-draft-model", spec.flags("draft-mtp", True, helpers))
        self.assertEqual(spec.flags("draft-mtp", False, helpers)["--spec-draft-model"], helpers[0])
        self.assertEqual(spec.flags("draft-dflash", True, helpers)["--spec-draft-model"], helpers[1])
        self.assertIsNone(spec.flags("draft-dflash", True, []))
        self.assertIsNone(spec.flags("draft-mtp", False, []))

    def test_every_choice_is_known_to_the_build(self):
        for moe in (True, False):
            for _name, cfg in spec.choices(True, ["dflash-a.gguf"], moe, False):
                for flag, value in cfg.items():
                    self.assertEqual(flagcheck.check(SPECS, flag, value), "")


class Measure(unittest.TestCase):
    def test_a_third_run_only_when_two_differ(self):
        self.assertEqual(measure.twice(lambda run: [100, 103][run - 1])["runs"], [100, 103])
        self.assertEqual(measure.twice(lambda run: [100, 80, 99][run - 1])["speed"], 99)

    def test_nonsense_is_seen(self):
        self.assertTrue(measure.looks_right("chat", {"content": "the the " * 60}, False))
        self.assertTrue(measure.looks_right("tool", {"content": "I wrote it."}, False))
        self.assertTrue(measure.looks_right("code", {"content": "```python\nclass Shelf(:\n```"}, False))
        code = measure.code_prompt(2).split("```python\n")[1].split("```")[0]
        self.assertIn("class Rack", code)
        self.assertEqual(measure.looks_right("code", {"content": f"```python\n{code}    def count(self):\n        return 1\n```"}, False, 2), "")

    def test_why_it_failed(self):
        full = "E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 1024.00 MiB on device 0: cudaMalloc failed: out of memory"
        self.assertEqual(verdict.why_failed(full)[0], "oom")
        self.assertEqual(verdict.why_failed("error: invalid argument: --foo")[0], "refused")
        self.assertEqual(verdict.why_failed("x\nGGML_ASSERT(a) failed\n")[0], "crash")


class Whole(unittest.TestCase):
    """The real session, runner and table against the fake server."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        self.card, self.starts = root / "card.json", root / "starts.txt"
        self.card.write_text(json.dumps({"idle": 700, "total": 12288, "used": 700}))
        snap = root / "Models" / "hub" / "models--org--Demo-35B-GGUF" / "snapshots" / "abc"
        make_gguf(snap / "Demo-35B-Q4_K_M.gguf", arch="qwen35moe", experts=64, ctx=262144)
        make_gguf(root / "Models" / "hub" / "models--org--Small-GGUF" / "snapshots" / "abc" / "Small-Q4_K_M.gguf", arch="qwen3", ctx=65536)
        self.env = mock.patch.dict(os.environ, {"FAKE_CARD": str(self.card), "FAKE_HELP": str(HELP), "FAKE_STARTS": str(self.starts), "FAKE_KIND": "moe"})
        self.env.start()
        self.gpu = mock.patch.object(gpu, "total_mib", lambda: 12288)
        self.gpu.start()
        self.app = App(root / "base", launcher=lambda: (FAKE, None))
        self.app.settings.update(models_dir=str(root / "Models"))
        next(m for m in self.app.get_scan()["models"] if "Demo" in m["id"])["quants"][0]["size_gb"] = 21     # only the number is used
        from core.speed import trial
        real = trial.Runner

        def made(*a, **k):
            r = real(*a, **k)
            self.runner_server = r.server
            return r
        self.made = mock.patch.object(trial, "Runner", made)
        self.made.start()
        self.app.settings.update(agent={"models.lean": False})      # speed alone, as before 12-29; the memory-saving way: test_the_saving_way
        self.tuner = self.new_tuner()
        self.key = "org/Demo-35B-GGUF::Q4_K_M"

    def new_tuner(self):
        def read():
            try:
                c = json.loads(self.card.read_text())
            except ValueError:                                 # caught while the fake was writing it
                return []
            used = c["used"] if self.server_on() else c["idle"]
            return [{"index": 0, "name": "Fake", "used": used, "total": c["total"], "load": 50}]
        return Tuner(self.app, ENTRIES, card=read)

    def server_on(self):
        r = getattr(self, "runner_server", None)
        return bool(r and r._proc and r._proc.poll() is None)

    def go(self, **kw):
        sid = kw.pop("resume", None)
        return self.tuner.resume(sid) if sid else self.tuner.start(kw.pop("quant", self.key), **kw)

    def tearDown(self):
        self.tuner.cancel()
        self.tuner.wait(20)
        self.app.server.stop()
        self.env.stop()
        self.gpu.stop()
        self.made.stop()
        self.tmp.cleanup()

    def started(self):
        return self.starts.read_text().splitlines() if self.starts.is_file() else []

    def test_moe_quick(self):
        sid = self.go(ctx="32768", kv="q8_0", quick=True)
        self.tuner.wait(120)
        v = self.tuner.view(sid)
        self.assertEqual(self.tuner.now["error"], "")
        self.assertEqual(v["state"], "done")
        rep = v["report"]
        self.assertGreater(rep["gain"], 0.2)
        self.assertIn("--moe-cache-mib", rep["best"])
        self.assertIn("--spec-default", rep["best"])
        self.assertLessEqual(len([t for t in v["trials"] if t["kind"] == "run"]), 10)
        self.assertEqual([e["does"] for e in rep["effects"] if e["label"].startswith("guess repeated text (")], ["helps"])
        for g in rep["guessing"]:                              # the fake: 200 tokens, 100 guesses, 60 right, 1.3 times as fast
            self.assertEqual(set(g["kinds"]), {"think", "code", "chat", "tool"})
            self.assertAlmostEqual(g["kinds"]["think"]["faster"], 0.3, delta=0.03)
        self.assertIn("needs", report.text(v))
        for line in self.started():
            self.assertIn("--ctx-size 32768", line)
            self.assertIn("--cache-type-v q8_0", line)
        self.assertNotIn("--n-cpu-moe", self.started()[0])     # plain auto first
        self.assertIn("faster than plain default auto", report.text(v))
        self.assertTrue(any("experts stays in video memory" in a for a in rep["advice"]))
        # use it, see it in the launch command, and go back
        mc = self.app.model_config
        mc.set_value("custom", self.key, "--n-cpu-moe 12 --mlock --chat-template chatml")
        before = json.dumps(mc._data(), sort_keys=True)
        self.tuner.use(sid)
        from core import launch
        cmd = launch.plan(self.app, ENTRIES, *self.app.find_quant(self.key))["args"]
        self.assertEqual(flagcheck.check_args(SPECS, cmd), [])
        base, config = apply.split(SPECS, cmd)
        self.assertEqual({k: str(x) for k, x in config.items()}, {k: str(x) for k, x in rep["best"].items()})
        self.assertIn("chatml", cmd)
        self.tuner.back(self.key)
        self.assertEqual(json.dumps(mc._data(), sort_keys=True), before)

    def test_the_saving_way(self):
        self.app.settings.update(agent={})
        mc = self.app.model_config
        mc.set_value("quants", self.key, {"load_mode": "mmap", "gpu_layers": "all", "fit": "off"})
        mc.set_value("custom", self.key, "--n-cpu-moe 36")
        sid = self.go(ctx="32768", kv="q8_0")
        self.tuner.wait(300)
        v = self.tuner.view(sid)
        self.assertEqual((self.tuner.now["error"], v["state"]), ("", "done"))
        self.assertIn("--moe-cache-fit", self.started()[0])
        self.assertTrue(all("--load-mode mmap" in x and "--load-mode none" not in x for x in self.started()))
        self.assertEqual(v["report"]["best"]["--moe-cache-cpu-share"], "0.8")
        self.assertIn("memory-saving start", report.text(v))
        self.tuner.use(sid)
        left = mc._data()["quants"][self.key]
        self.assertEqual((left["load_mode"], left["moe_cache_fit"]), ("mmap", True))
        self.assertNotIn("gpu_layers", left)
        self.assertNotIn("--n-cpu-moe", mc.get_value("custom", self.key) or "")
        self.tuner.fresh(self.key)
        self.assertNotIn("moe_cache_fit", mc._data()["quants"][self.key])
        self.tuner.back(self.key)
        self.assertEqual(mc.get_value("custom", self.key), "--n-cpu-moe 36")

    def test_the_start_that_does_not_load_is_given_up(self):
        self.app.settings.update(agent={})
        with mock.patch.dict(os.environ, {"FAKE_NOCACHE": "1"}):
            sid = self.go(ctx="32768", quick=True)
            self.tuner.wait(120)
        v = self.tuner.view(sid)
        self.assertEqual(v["state"], "done")
        self.assertNotIn("--moe-cache-fit", v["report"]["best"])
        from core import lean
        self.assertEqual(lean._bad(self.app).load()["bad"], [self.key])

    def other_engine(self, tag, boost):
        """A second llama.cpp program in runtime/, as llama_builds.install leaves it."""
        folder = Path(self.app.base) / "runtime" / f"llama.cpp-unsloth-{tag}"
        folder.mkdir(parents=True)
        exe = folder / "llama-server"
        exe.write_text(f"#!/bin/sh\nFAKE_BOOST={boost} exec {sys.executable} {FAKE[1]} \"$@\"\n")
        exe.chmod(0o755)
        (folder / "build.json").write_text(json.dumps({"tag": tag, "source": "unsloth"}))
        return str(exe)

    @unittest.skipIf(os.name == "nt", "the stand-in program is a shell script")
    def test_another_llama_program_is_measured_too(self):
        exe = self.other_engine("b9-mix", 1.5)
        sid = self.go(ctx="32768", kv="q8_0", quick=True)
        self.tuner.wait(150)
        v = self.tuner.view(sid)
        self.assertEqual((self.tuner.now["error"], v["state"]), ("", "done"))
        self.assertEqual(v["report"]["best"].get("@engine"), exe)
        self.assertIn("Unsloth b9-mix", json.dumps(v["report"]["effects"]))
        self.assertIn("With this llama.cpp program", report.text(v))
        self.assertNotIn("@engine", json.dumps([t["flags"] for t in v["trials"]]) + self.starts.read_text())
        old = self.app.server_path()
        got = self.tuner.use(sid)
        self.assertEqual(self.app.server_path(), old)              # the other models keep theirs
        self.assertEqual(self.app.model_config.get_value("engine", self.key), exe)
        self.assertIn("Other models keep theirs", got["warnings"][-1])
        self.assertNotIn("@engine", json.dumps(self.app.model_config._data()))
        self.tuner.back(self.key)
        self.assertIsNone(self.app.model_config.get_value("engine", self.key))

    @unittest.skipIf(os.name == "nt", "the stand-in program is a shell script")
    def test_a_slower_one_is_not_used(self):
        self.other_engine("b9-mix", 0.7)
        sid = self.go(ctx="32768", kv="q8_0", quick=True)
        self.tuner.wait(150)
        self.assertNotIn("@engine", self.tuner.view(sid)["report"]["best"])

    def test_full_test_of_a_moe_and_of_a_dense_model_too_big_for_the_card(self):
        for kind, flag in (("moe", "--n-cpu-moe"), ("dense", "--n-cpu-ffn")):
            info = next(m for m in self.app.get_scan()["models"] if "Demo" in m["id"])["info"]
            info["moe"] = kind == "moe"
            with mock.patch.dict(os.environ, {"FAKE_KIND": kind}):
                sid = self.go(ctx="32768")
                self.tuner.wait(300)
            v = self.tuner.view(sid)
            self.assertEqual((v["state"], self.tuner.now["error"]), ("done", ""))
            self.assertIn(flag, v["report"]["best"])
            self.assertGreater(v["report"]["gain"], 0.2)
            self.assertGreaterEqual(v["report"]["best_result"]["free"], verdict.OVERFULL_MIB)
            self.assertEqual(len([t for t in v["trials"] if t["kind"] == "confirm"]), 2)
            said = " ".join(v["report"]["advice"])
            self.assertIn("experts stays" if kind == "moe" else "offload to main memory is needed", said)

    def test_cancel_keeps_results_and_resume_goes_on(self):
        with mock.patch.dict(os.environ, {"FAKE_SLOW": "0.15"}):
            sid = self.go(ctx="32768", quick=True)
            end = time.time() + 60
            while time.time() < end and not [t for t in self.tuner.table.trials(sid) if t["state"] == "done"]:
                time.sleep(0.05)
            time.sleep(0.4)
            self.tuner.cancel()
            t0 = time.time()
            self.tuner.wait(30)
            self.assertLess(time.time() - t0, 8)
        v = self.tuner.view(sid)
        self.assertEqual(v["state"], "paused")
        done = [t["label"] for t in v["trials"]]
        self.assertIn("plain default auto", done)
        self.assertNotIn("running", [t["state"] for t in v["trials"]])
        n = len(self.started())
        self.tuner = self.new_tuner()                          # as after an app restart
        self.go(resume=sid)
        self.tuner.wait(120)
        self.assertEqual(self.tuner.view(sid)["state"], "done")
        plain = [x for x in self.started()[n:] if "--fit" not in x and "--ubatch" not in x and "--spec" not in x]
        self.assertEqual(plain, [], "plain auto was measured again after resuming")

    def test_a_crashing_setting_is_skipped(self):
        with mock.patch.dict(os.environ, {"FAKE_BAD": "--spec-default"}):
            sid = self.go(ctx="32768", quick=True)
            self.tuner.wait(120)
        v = self.tuner.view(sid)
        self.assertEqual(v["state"], "done")
        bad = [t for t in v["trials"] if "--spec-default" in t["flags"]][0]
        self.assertEqual(bad["state"], "failed")
        self.assertIn("GGML_ASSERT", bad["why"])
        self.assertNotIn("--spec-default", v["report"]["best"])
        self.assertTrue(v["report"]["best"])

    def test_nonsense_answers_are_not_used(self):
        with mock.patch.dict(os.environ, {"FAKE_FOOL": "--spec-default"}):
            sid = self.go(ctx="32768", quick=True)
            self.tuner.wait(120)
        v = self.tuner.view(sid)
        self.assertNotIn("--spec-default", v["report"]["best"])
        self.assertIn("answers got worse", " ".join(t["why"] for t in v["trials"]))

    def test_small_dense_model_fits_and_unset_context_is_pinned(self):
        with mock.patch.dict(os.environ, {"FAKE_KIND": "small"}):
            sid = self.go(quant="org/Small-GGUF::Q4_K_M")
            self.tuner.wait(120)
        v = self.tuner.view(sid)
        self.assertEqual(v["state"], "done", self.tuner.now)
        self.assertIn("fits fully in video memory at f16 chat memory with 41k context", " ".join(v["report"]["advice"]))
        self.assertNotIn("--ctx-size", self.started()[0])
        self.assertTrue(all("--ctx-size 40960" in x for x in self.started()[1:]))
        self.assertFalse(any("--n-cpu-ffn" in x for x in self.started()))

    def test_a_trial_that_killed_the_pc_twice_is_skipped(self):
        from core.speed.table import tag
        t = self.tuner.table
        sid = t.new(self.key, "4096", "f16", "quick", "b", {})
        for _ in range(2):
            t.begin(sid, tag({"--threads": "4"}, "run"), {"--threads": "4"}, "x")
        got = self.tuner._trial(sid, None, {}, {"--threads": "4"}, "x", "run")     # no runner: it must not be started
        self.assertFalse(got["ok"])
        self.assertIn("PC stopped", got["why"])


if __name__ == "__main__":
    unittest.main()
