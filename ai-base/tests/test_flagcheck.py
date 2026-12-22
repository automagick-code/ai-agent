"""core/flagcheck.py against the real --help text of llama.cpp (catalog/llama-help.txt), and core/vram.py."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import catalog, flagcheck, vram
from tests.test_speed import FAKE, HELP, SPECS


class Flags(unittest.TestCase):
    def ok(self, flag, value=None):
        self.assertEqual(flagcheck.check(SPECS, flag, value), "", (flag, value))

    def bad(self, words, flag, value=None):
        self.assertIn(words, flagcheck.check(SPECS, flag, value))

    def test_values(self):
        self.ok("-ngl", "auto"); self.ok("--n-gpu-layers", "99"); self.bad("whole number", "-ngl", "most")
        self.ok("--cache-type-k", "q8_0"); self.bad("turbo3", "--cache-type-k", "turbo3")
        self.ok("--spec-type", "ngram-mod,draft-mtp"); self.bad("draft-foo", "--spec-type", "ngram-mod,draft-foo")
        self.ok("--load-mode", "mmap+mlock"); self.ok("--temp", "0.6"); self.bad("whole", "--top-k", "20.5")
        self.ok("--no-mmproj-offload"); self.bad("no value", "--cpu-moe", "3"); self.bad("needs a value", "--threads")
        self.ok("--n_cpu_moe", "3")                            # llama.cpp turns _ into - itself

    def test_renamed_and_removed(self):
        self.bad("now --load-mode mlock", "--mlock")
        self.bad("use --spec-draft-n-max", "--draft-max", "8")
        self.bad("does not have --made-up", "--made-up")

    def test_reads_every_line_that_starts_with_a_flag(self):
        heads = [x for x in HELP.read_text(encoding="utf-8").splitlines() if x.startswith("-") and not x.startswith("-----")]
        self.assertEqual(len({id(s) for s in SPECS.values()}), len(heads))

    def test_pairs_know_which_flags_take_a_value(self):
        self.assertEqual(flagcheck.pairs(SPECS, ["--cpu-moe", "-ngl", "-1", "--jinja"]), [("--cpu-moe", None), ("-ngl", "-1"), ("--jinja", None)])

    def test_saved_settings_after_an_update(self):
        entries = catalog.settings(catalog.load())
        data = {"app": {"ubatch_size": 1024}, "quants": {"m::Q4": {"moe_cache_mib": "auto", "kv_cache_type": "q8_0", "fit_percent": 92, "cpu_moe": False}},
                "custom": {"m::Q4": "--mlock --threads 6", "_all": "--draft-max 4"}, "exact": {}}
        got = flagcheck.check_saved(SPECS, entries, data)
        self.assertEqual(len(got), 3, got)
        self.assertIn("--load-mode mlock", " ".join(got))
        self.assertTrue(any("only takes a number" in x for x in flagcheck.check_catalog(SPECS, entries)))

    def test_the_build_is_asked_once_per_version(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"FAKE_HELP": str(HELP)}):
            real, asked = subprocess.run, []
            with mock.patch.object(subprocess, "run", lambda *a, **k: asked.append(1) or real(*a, **k)):
                one = flagcheck.known(FAKE, None, tmp)
                self.assertEqual(flagcheck.known(FAKE, None, tmp)[1], one[1])
                self.assertEqual(len(asked), 1)
                with mock.patch.object(flagcheck, "build_id", lambda exe: "newer build"):
                    self.assertTrue(flagcheck.report(FAKE, None, tmp, [], {})["text"])
                self.assertEqual(len(asked), 2)
            self.assertEqual(one[0], SPECS)
            self.assertIn("newer build", json.loads((Path(tmp) / "flag_help.json").read_text(encoding="utf-8")))


class Vram(unittest.TestCase):
    def test_two_cards_and_a_field_that_is_not_reported(self):
        got = vram.parse("0, NVIDIA GeForce RTX 3060, 1523, 12288, 7\n1, NVIDIA GeForce GTX 1050 Ti, 300, 4096, [N/A]\n")
        self.assertEqual([(c["index"], c["used"], c["total"], c["load"]) for c in got], [(0, 1523, 12288, 7), (1, 300, 4096, None)])

    def test_peak_per_card(self):
        steps = iter([[{"index": 0, "name": "A", "used": u, "total": 1000, "load": 5}] for u in (100, 900, 300)])
        m = vram.Monitor(source=lambda: next(steps))
        for _ in range(4):                                     # the fourth look fails, and that is fine
            m.look()
        card = m.report()["cards"][0]
        self.assertEqual((card["peak"], card["free_at_peak"], card["used"]), (900, 100, 300))

    def test_no_card(self):
        for broken in (mock.Mock(side_effect=FileNotFoundError()), mock.Mock(side_effect=subprocess.TimeoutExpired("x", 1)),
                       mock.Mock(return_value=mock.Mock(returncode=9, stdout="NVIDIA-SMI has failed"))):
            self.assertEqual(vram.read(broken), [])
        with vram.Monitor(every=0.01, source=lambda: []) as m:
            pass
        self.assertFalse(m.report()["gpu"])
        self.assertIn("No NVIDIA", m.report()["text"])


if __name__ == "__main__":
    unittest.main()
