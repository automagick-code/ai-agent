"""Everything asked for gets a step and is checked at the end (12-21 task logtimes_fix: README.md asked, no step, "I wrote it")."""
from __future__ import annotations

import unittest
from pathlib import Path

from core.workplan import asks, jobs
from tests.test_driver import Drive

LOGTIMES = (r"In C:\p\logtimes2, fix one thing in logtimes.py: the FIRST request's drafted tokens are the running totals; they should be empty. "
            "Add a test for it with lines copied from sample.log. All tests must pass (python -m unittest discover -s tests from that folder). "
            "Then write README.md: how to use the tool, and put the result of running python logtimes.py sample.log --summary in it (run it).")


class Files(unittest.TestCase):
    def test_what_is_asked(self):
        for text, want in (
                (LOGTIMES, ["README.md"]),
                ("Add reserve() to shelf/store.py, write docs/RESERVE.md and add a line to CHANGELOG.md.", ["docs/RESERVE.md", "CHANGELOG.md"]),
                ("Write README.md. Also add a line about the fix to CHANGELOG.md.", ["README.md", "CHANGELOG.md"]),   # 12-21 task tally
                ("Write README.md and docs/USE.md for it.", ["README.md", "docs/USE.md"]),
                ("Fix the bug in store.py. Don't write README.md.", []),
                ("Read notes.md and tell me what it says.", []),
                ("Convert data/loans.csv to loans.json", ["loans.json"]),
                ("Build a tool that reads out.csv and saves peaks.csv, with tests and a README.md", ["README.md"])):
            self.assertEqual(asks.files(text), want, text)

    def test_each_ask_has_a_step(self):
        kinds = [(k, t) for k, t, *_ in jobs.steps("fix", LOGTIMES)]
        self.assertEqual([k for k, _ in kinds], ["check", "find", "change", "write", "check", "write"])
        self.assertIn("README.md", kinds[-1][1])
        rows = jobs.steps("feature", r"In C:\p, add x() to a.py, write docs/X.md and add a line to CHANGELOG.md. Then reset the project.")
        self.assertEqual([r[1].split()[1] for r in rows[-3:-1]], ["docs/X.md", "CHANGELOG.md"])
        self.assertEqual(rows[-1][2], "reset")

    def test_a_plain_job_is_unchanged(self):
        m = r"In C:\p, the tests fail. Fix the code so all tests pass. Don't change the tests."
        self.assertEqual([r[0] for r in jobs.steps("fix", m)], ["check", "find", "change", "check"])

    def test_the_answer_claims_it(self):
        self.assertEqual(asks.unwritten("**README.md:** I wrote it with usage.", ["README.md"]), "README.md")
        self.assertEqual(asks.unwritten("README.md was not written.", ["README.md"]), "")
        self.assertEqual(asks.unwritten("Fixed the bug.", ["README.md"]), "")


class Claimed(unittest.TestCase):
    def test_a_file_spoken_of_as_changed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for n in ("README.md", "cli.py", "tracker.py"):
                (Path(d) / n).write_text("x", encoding="utf-8")
            said = "- `cli.py` got the new `budget` command.\n- `README.md` documents the new command and the warning output.\nI looked at tracker.py for the totals."
            self.assertEqual(asks.claimed(said, [str(Path(d) / "cli.py")], d), ["README.md"])
            self.assertEqual(asks.claimed("README.md was not updated.", [], d), [])
            self.assertEqual(asks.claimed("notes.md documents it", [], d), [])


class Details(unittest.TestCase):
    def test_what_stands_after_a_colon_is_one_job(self):
        from core.workplan import clauses
        said = "Build me a small habit tracker in C:\\p\\habits: add habits, tick them off per day, show streaks, export to CSV. With tests."
        self.assertEqual(clauses.extras(said, "feature", jobs.classify), [])
        two = "In C:\\p, add a method Shelf.titles() and rename the field loaned_to to borrower."
        self.assertEqual(len(clauses.extras(two, "feature", jobs.classify)), 1)


class TaskScore(unittest.TestCase):
    def test_a_missing_asked_file_fails_the_task(self):
        import tempfile
        from web import api_bench
        with tempfile.TemporaryDirectory() as d:
            message = f"In {d}, fix the bug. Then write README.md."
            self.assertEqual(api_bench._asked_files(message), {"wrote README.md": False})
            (Path(d) / "README.md").write_text("x", encoding="utf-8")
            self.assertEqual(api_bench._asked_files(message), {"wrote README.md": True})


class Ending(Drive):
    def test_a_file_never_written_is_caught(self):
        """The plan has no step for it (as before 12-21): the app sees it at the end, opens one, and the file gets written."""
        job = f"In {self.play}, the tests fail. Fix the code so all tests pass. Then write NOTES.md: what each bug was."
        real, jobs.steps = jobs.steps, jobs._steps
        try:
            said = self.say(job, [self.found()], self.fixes(), [("done", {"answer": "Fixed all four."})],
                            "All fixed. NOTES.md: I wrote it with the four bugs.",
                            [("write_file", {"path": self.p("NOTES.md"), "content": "# Bugs\nISBN X, remove, case, sort.\n"})],
                            [("done", {"answer": "NOTES.md"})], "All fixed, and NOTES.md is written.")
        finally:
            jobs.steps = real
        self.assertTrue((self.play / "NOTES.md").is_file())
        self.assertIn("was written, but it was not", str(self.sent))
        self.assertNotIn("NOT written", said)

    def test_still_not_written_is_said(self):
        job = f"In {self.play}, the tests fail. Fix the code so all tests pass. Then write NOTES.md: what each bug was."
        real, jobs.steps = jobs.steps, jobs._steps
        try:
            said = self.say(job, [self.found()], self.fixes(), [("done", {"answer": "Fixed all four."})],
                            "All fixed.", [("stuck", {"why": "n/a"})], "All fixed.", "All fixed.", "All fixed.")
        finally:
            jobs.steps = real
        self.assertFalse(Path(self.p("NOTES.md")).is_file())
        self.assertTrue("Not finished" in said or "not done: write NOTES.md" in said, said[-600:])


if __name__ == "__main__":
    unittest.main()
