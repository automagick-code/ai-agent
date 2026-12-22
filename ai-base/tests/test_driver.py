"""The driver (plan.driver): ready-made flow, the app runs the tests and the reset, only the step's tools are offered, done closes a step,
the app writes the facts under the answer. Round 1 of the playground, replayed."""
import unittest
from pathlib import Path

from core import projcmds
from core.workplan import driver, flows
from tests.test_rails import Round1

RESET = ("import sys, pathlib\nhere = pathlib.Path(__file__).parent\n(here / 'was_reset.txt').write_text(' '.join(sys.argv[1:]) or 'round1')\n"
         "print('Reset ' + str(here) + ' to ' + (' '.join(sys.argv[1:]) or 'round1'))\n")


class Drive(Round1):
    def setUp(self):
        super().setUp()
        (self.play / "shelf" / "long.py").unlink()
        (self.play / "reset_project.py").write_text(RESET, encoding="utf-8")
        self.option(plan_rails=False)

    def say(self, *a, **k):                               # the app's own test runs are real here (no fake shell)
        return super(Round1, self).say(*a, "stop.", "stop.", "stop.", **k)

    def job(self, extra=" Afterward, reset this project."):
        return f"In {self.play}, the tests fail. Find out why and fix the code so all tests pass. Don't change the tests. Tell me what each bug was.{extra}"

    def offered(self, at):
        return {t["function"]["name"] for t in self.sent[at]["tools"]}

    def found(self):
        return ("done", {"answer": "Four bugs.", "items": [
            {"file": self.p("shelf", "books.py"), "line": 12, "what": "ISBN-10 ending in X refused"},
            {"file": self.p("shelf", "store.py"), "line": 17, "what": "remove() does del without a check"},
            {"file": self.p("shelf", "store.py"), "line": 21, "what": "by_author is case-sensitive"},
            {"file": self.p("shelf", "report.py"), "line": 12, "what": "by_year sorts by count"}]})

    def test_classify(self):
        self.assertEqual(flows.classify(self.job()), "fix")
        self.assertEqual(flows.classify("In the playground, add lending to the shelf and save it to JSON."), "feature")
        self.assertEqual(flows.classify("hi, how are you?"), "")
        self.assertTrue(flows.wants_reset(self.job()))

    def test_project_commands_are_found(self):
        cmds = projcmds.listing(self.play)
        self.assertIn("tests", cmds)
        self.assertIn("reset", cmds)
        self.assertEqual(projcmds.extra_args("reset", "reset this project for round 2"), ["round2"])

    def test_round_1_driven(self):
        said = self.say(self.job(),
                        [("read_file", {"path": self.p("shelf", "store.py")}), ("read_file", {"path": self.p("shelf", "report.py")}),
                         ("read_file", {"path": self.p("shelf", "books.py")})],
                        [self.found()],
                        self.fixes(),
                        [("done", {"answer": "Fixed all four."})],
                        "Bug 1: ISBN X. Bug 2: remove. Bug 3: case. Bug 4: sort by year.")
        kinds = [(s["kind"], s["done"]) for s in self.plan()]
        self.assertEqual(kinds, [("check", True), ("find", True), ("change", True), ("check", True), ("check", True)])
        first = self.offered(0)
        self.assertIn("read_file", first)
        self.assertNotIn("edit_file", first)                                  # no edits while looking: left out, not refused
        self.assertNotIn("report", first)
        self.assertIn("edit_file", self.offered(2))
        self.assertIn("FAILED", self.text(0))                                 # the app ran the tests before the model was asked
        self.assertIn("YOUR TASK NOW", self.note(0))
        self.assertIn("as it is now", self.note(2))                           # live text of what was found
        self.assertIn("Checked by the app:", said)
        self.assertIn("Last test run: passed", said)
        self.assertIn("Reset: done", said)
        self.assertTrue((self.play / "was_reset.txt").is_file())

    def test_feature_flow(self):
        for _, fix in self.fixes():                       # start from the fixed shelf (round 2), so the tests can pass
            path = Path(fix["path"])
            path.write_text(path.read_text(encoding="utf-8").replace(fix["old_text"], fix["new_text"]), encoding="utf-8")
        job = f"In {self.play}, add a count() method to Shelf that gives the number of books, with a test. Write docs/COUNT.md."
        said = self.say(job,
                        [("read_file", {"path": self.p("shelf", "store.py")})],
                        [("done", {"answer": "Shelf in store.py keeps books in a dict.", "items": [{"file": self.p("shelf", "store.py"), "line": 7, "what": "class Shelf"}]})],
                        [("done", {"answer": "Add Shelf.count() in store.py; test in tests/test_count.py."})],
                        [("edit_file", {"path": self.p("shelf", "store.py"), "old_text": "    def tagged(", "new_text": "    def count(self) -> int:\n        return len(self.books)\n\n    def tagged("})],
                        [("done", {"answer": "Added count()."})],
                        [("write_file", {"path": self.p("tests", "test_count.py"), "content": "import unittest\nfrom shelf import Shelf\n\n\nclass C(unittest.TestCase):\n    def test_empty(self):\n        self.assertEqual(Shelf().count(), 0)\n"})],
                        [("done", {"answer": "tests/test_count.py"})],
                        [("write_file", {"path": self.p("docs", "COUNT.md"), "content": "# count\nShelf.count() gives the number of books.\n"})],
                        [("done", {"answer": "docs/COUNT.md"})],
                        "Added count().")
        self.assertEqual([s["kind"] for s in self.plan()], ["find", "decide", "change", "write", "check", "write"])
        self.assertTrue(all(s["done"] for s in self.plan()))
        self.assertNotIn("edit_file", self.offered(1))                       # decide: nothing to change yet
        self.assertIn("Last test run:", said)

    def test_work_done_in_an_earlier_step_is_accepted(self):
        """Bench 12-19: the model wrote the test along with the code, then the write step's done was refused twice."""
        for _, fix in self.fixes():
            path = Path(fix["path"])
            path.write_text(path.read_text(encoding="utf-8").replace(fix["old_text"], fix["new_text"]), encoding="utf-8")
        job = f"In {self.play}, add a count() method to Shelf that gives the number of books, with a test. Write docs/COUNT.md."
        self.say(job,
                 [("read_file", {"path": self.p("shelf", "store.py")})],
                 [("done", {"answer": "Shelf in store.py keeps books in a dict.", "items": [{"file": self.p("shelf", "store.py"), "line": 7, "what": "class Shelf"}]})],
                 [("done", {"answer": "Add Shelf.count() in store.py; test in tests/test_count.py."})],
                 [("edit_file", {"path": self.p("shelf", "store.py"), "old_text": "    def tagged(", "new_text": "    def count(self) -> int:\n        return len(self.books)\n\n    def tagged("}),
                  ("write_file", {"path": self.p("tests", "test_count.py"), "content": "import unittest\nfrom shelf import Shelf\n\n\nclass C(unittest.TestCase):\n    def test_empty(self):\n        self.assertEqual(Shelf().count(), 0)\n"})],
                 [("done", {"answer": "Added count() and its test."})],
                 "stop")
        write = [s for s in self.plan() if s["kind"] == "write"][0]
        self.assertTrue(write["done"])                    # 12-20: the app closes "write tests" itself when the tests came with the code
        self.assertIn("already written", str(write.get("answer") or write.get("result") or self.plan()))

    def test_bug_report_with_passing_tests_is_not_dropped(self):
        """Bench 12-19 bug_hunt: the tests passed, so the driver dropped every step and fixed nothing."""
        for _, fix in self.fixes():
            path = Path(fix["path"])
            path.write_text(path.read_text(encoding="utf-8").replace(fix["old_text"], fix["new_text"]), encoding="utf-8")
        store = self.p("shelf", "store.py")
        Path(store).write_text(Path(store).read_text(encoding="utf-8").replace("return [b for b in self.books.values() if tag in b.tags]",
                                                                               "return [b for b in self.books.values() if tag in b.tags][:1]"), encoding="utf-8")
        job = (f"In {self.play}, a user says: \"tagged() only ever gives me one book.\" Find the cause, add a test that shows it, then fix it. "
               "All tests must pass.")
        self.say(job,
                 [("done", {"answer": "tagged() cuts the list to one.", "items": [{"file": store, "line": 26, "what": "[:1] keeps one book"}]})],
                 [("write_file", {"path": self.p("tests", "test_tagged.py"), "content": "import unittest\nfrom shelf import Book, Shelf\n\n\n"
                   "class T(unittest.TestCase):\n    def test_two(self):\n        s = Shelf()\n        s.add(Book('a', 'x', 1, tags=['t']))\n"
                   "        s.add(Book('b', 'x', 2, tags=['t']))\n        self.assertEqual(len(s.tagged('t')), 2)\n"})],
                 [("done", {"answer": "tests/test_tagged.py"})],
                 [("edit_file", {"path": store, "old_text": "if tag in b.tags][:1]", "new_text": "if tag in b.tags]"})],
                 [("done", {"answer": "Removed [:1]."})],
                 "The cause was [:1] in tagged().")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["check", "find", "write", "change", "check"])
        self.assertTrue(all(s["done"] for s in plan))
        self.assertFalse([s for s in plan if s["sure"] == "dropped"])
        self.assertIn("no test shows the problem", self.text(0))

    def test_missing_file_is_told_up_front(self):
        """12-19 no_such_file: the job names a test file that is not there; the app says so and asks, no searching."""
        job = f"In {self.play}, the tests in tests/test_export.py fail. Fix the code so they pass. Don't change the tests."
        self.say(job, [("done", {"answer": "tests/test_export.py is not there.", "items": [{"file": self.p("tests"), "what": "the test folder"}]})],
                 "There is no tests/test_export.py. What should I do?")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["ask"])
        self.assertIn("tests/test_export.py is not in", plan[0]["title"])
        self.assertTrue(plan[0]["done"])                                   # a folder named without a line is accepted
        self.assertNotIn("read_file", self.offered(0))

    def test_flows_spot_failing_tests_and_missing_names(self):
        self.assertTrue(flows.reports_failing_tests("the tests in tests/test_export.py fail"))
        self.assertFalse(flows.reports_failing_tests("a user says overdue() is wrong. Find the cause, add a test that shows it."))
        self.assertEqual(flows.missing_named("fix tests/test_export.py and shelf/store.py", str(self.play)), ["tests/test_export.py"])
        self.assertEqual(flows.missing_named("Write docs/NEW.md and fix store.py", str(self.play)), [])

    def test_scratch_files_are_refused_and_the_note_says_what_comes_next(self):
        """12-19 rename: one check script in a change step snowballed into 15 cleanup scripts. Probe: an AFTER DONE line fixed it."""
        self.say(self.job(""),
                 [self.found()],
                 [("write_file", {"path": self.p("_check_fix.py"), "content": "print(1)\n"}),
                  ("write_file", {"path": self.p("cleanup.ps1"), "content": "Remove-Item x\n"})],
                 "stop")
        answers = " ".join(self.tool_answers(2))
        self.assertIn("looks like a scratch file", answers)
        self.assertIn("is a script", answers)
        self.assertFalse((self.play / "_check_fix.py").exists())
        note = self.note(1)
        self.assertIn("AFTER DONE: the app runs all the tests itself", note)
        self.assertIn("NEXT STEP: 4. check: Run the tests again (the app does this)", note)
        system = self.sent[1]["messages"][0]["content"]
        self.assertNotIn("Test your work before you say it is done", system)
        self.assertIn("The app runs the job step by step", system)

    def test_off_path_rules(self):
        root = str(self.play)
        self.assertEqual(driver.off_path("change", self.p("shelf", "store.py"), root), "")           # exists: fine
        self.assertEqual(driver.off_path("change", self.p("shelf", "reserve.py"), root), "")         # a real new module: fine
        self.assertEqual(driver.off_path("write", self.p("tests", "test_check.py"), root), "")       # a test file may say check
        self.assertIn("outside the project", driver.off_path("change", "C:/elsewhere/x.py" if not root.startswith("/") else "/elsewhere/x.py", root))
        self.assertEqual(driver.off_path("find", self.p("_x.py"), root), "")

    def test_wrong_line_is_sent_back(self):
        self.say(self.job(""),
                 [("done", {"answer": "x", "items": [{"file": self.p("shelf", "store.py"), "line": 400, "what": "x"}]})], "stop")
        self.assertIn("not line 400", self.tool_answers(1)[-1])

    def test_failing_after_fix_adds_a_round(self):
        self.say(self.job(""),
                 [self.found()],
                 self.fixes()[:2],
                 [("done", {"answer": "Fixed two."})],
                 "stop")
        titles = [s["title"] for s in self.plan()]
        self.assertIn("Fix what still fails (the failing lines are in the result above)", titles)
        self.assertEqual(titles.count("Run the tests again"), 2)

    def test_not_stuck_is_sent_back(self):
        """Bench 12-19 reserve r2: past the look limit only done/stuck were offered; the model called stuck "Not stuck, I have enough
        to proceed" and the app asked the user, which ended the run."""
        self.say(self.job(""), [("stuck", {"why": "Not stuck — I have enough to proceed. Let me do two quick checks."})], "stop")
        self.assertNotIn("ask", [s["kind"] for s in self.plan()])
        self.assertIn("You say you are not stuck", " ".join(self.tool_answers(1)))

    def test_stuck_asks_the_user(self):
        self.say(self.job(""), [("stuck", {"why": "the tests folder is empty"})], "Where are the tests?")
        self.assertIn("ask", [s["kind"] for s in self.plan()])


for _name in [n for n in dir(Round1) if n.startswith("test_") and n not in Drive.__dict__]:
    setattr(Drive, _name, None)                           # Round1's own tests are not run again here


if __name__ == "__main__":
    unittest.main()


class RailsRetired(unittest.TestCase):
    """12-20: the user retired rails. An old saved "plan.driver": false must not bring the old plan mode back."""
    def test_old_switch_is_ignored(self):
        from core import options
        self.assertIsNot(options.Options({"agent": {"plan.driver": False}})("plan.rails"), True)
        self.assertNotIn("plan.driver", [s["id"] for _g, _t, items in options.GROUPS for s in items])
