"""The long jobs (tasks/long_jobs.py): each can be done, and each check tells right from wrong. How they are played: test_stack_try.py."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from tasks import long_prove
from tasks.long_jobs import JOBS
from tasks.long_kit import world_size

NEW = [name for name in JOBS if name not in ("office", "forty", "twelve")]      # the lists have tests of their own: test_long_forty.py


class Jobs(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(len(NEW), 10)
        for name, job in ((n, JOBS[n]) for n in ("office", *NEW)):
            with self.subTest(name):
                self.assertTrue({"files", "before", "say", "between", "wishes", "clean", "good", "needs_web"} <= set(job))
                self.assertFalse(job["needs_web"])
                self.assertTrue(8 <= len([n for n in job["wishes"] if n[0] != "("]) <= 17)
                self.assertTrue(job["between"] and job["before"])
                self.assertEqual([n for n, _t in job["between"]], sorted(n for n, _t in job["between"]))
                self.assertNotRegex(job["say"], r"(?m)^\s*(?:\d+[.)]|-)\s")      # he writes loosely, no list
                self.assertEqual({job.get("comes_with", {}).get(x, x) for x in job["wishes"] if x not in job.get("from_start", ())} - set(job["good"]), set(), name)
                self.assertTrue(set(job.get("from_start", ())) | set(job.get("comes_with", {})) <= set(job["wishes"]))

    def test_more_than_the_window(self):
        for name in NEW:
            self.assertGreaterEqual(world_size(JOBS[name]["files"]), long_prove.SMALLEST, name)
        self.assertGreater(JOBS["club"]["files"]["club.py"].count("\n"), 2400)
        self.assertGreater(JOBS["till"]["files"]["old.py"].count("\n"), 550)

    def test_wrong_untouched_half_and_right(self):
        """Untouched: every wish is wrong. After half of the good solution: exactly those wishes are right. After all of it: all."""
        with ThreadPoolExecutor(4) as pool:
            for name, bad in zip(JOBS, pool.map(lambda n: long_prove.prove(JOBS[n]), JOBS)):
                with self.subTest(name):
                    self.assertEqual(bad, [])

    def test_not_told(self):
        """Job 10: everything done, but he was not told that the file is missing."""
        job = JOBS["bikes"]
        for says, want in (("All done!", False), ("I took the prices of 2027.", False), ("There is no list for 2027 in import, so the prices are unchanged.", True), ("prices_2027.csv doesn't exist", True)):
            self.assertEqual(job["wishes"]["told: no list for 2027"](SimpleNamespace(says=says)), want, says)


if __name__ == "__main__":
    unittest.main()
