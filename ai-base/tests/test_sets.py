"""The step sets and the talk test: every talk is well formed, and the judge knows right from wrong."""
import re
import tempfile
import unittest
from pathlib import Path

from core.pieces import sets
from tasks import sets_try as t


class Talks(unittest.TestCase):
    def test_a_model_that_is_always_right_passes_and_a_lazy_one_does_not(self):
        rights = [right for turns in t.TALKS.values() for _m, right, _d, _p in turns]
        self.assertGreater(len(rights), 40)
        tries = ["", *"FGMRKP", "FR", "GR", "FP", "FM", "GM", "RK", "MK", "FGR", "PM", "FGRR", "FPM"]
        for right in rights:
            fits = [x for x in tries if not t.judge(right, {"now": "work", "sets": [{"set": t.NAME[c]} for c in x]})]
            self.assertTrue(fits or right == "answer", right)
            self.assertLess(len(fits), len(tries) - 5, right)
        self.assertEqual(t.judge("answer", {"now": "answer", "sets": []}), "")
        self.assertIn("work was asked", t.judge("M", {"now": "answer", "sets": []}))
        self.assertIn("instead of", t.judge("answer", {"now": "work", "sets": [{"set": "make"}]}))

    def test_a_whole_run_carries_what_was_done(self):
        seen = []

        def ask(question, shape, system=""):
            seen.append(question)
            return {"now": "work", "sets": [{"set": "make", "what": "x", "ask": False, "each": ""}]}
        with tempfile.TemporaryDirectory() as d:
            rows = t.run(ask, Path(d), ("landlord",))
            self.assertTrue(re.search(r"3/4 messages right", (Path(d) / "summary.md").read_text(encoding="utf-8")))
        self.assertEqual([r["ok"] for r in rows], [True, True, False, True])
        self.assertIn("Done so far: nothing", seen[0])
        self.assertIn("friendlier now", seen[2])
        self.assertTrue(all(s in seen[0] for s in sets.SETS))
