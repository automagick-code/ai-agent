"""The driver (plan.driver): ready-made flow, the app runs the tests and the reset, only the step's tools are offered, done closes a step,
the app writes the facts under the answer. Round 1 of the playground, replayed."""
import unittest
from pathlib import Path

from core import projcmds
from core.workplan import flows
from tests.test_rails import Round1

RESET = ("import sys, pathlib\nhere = pathlib.Path(__file__).parent\n(here / 'was_reset.txt').write_text(' '.join(sys.argv[1:]) or 'round1')\n"
         "print('Reset ' + str(here) + ' to ' + (' '.join(sys.argv[1:]) or 'round1'))\n")


class Drive(Round1):
    def setUp(self):
        super().setUp()
        (self.play / "shelf" / "long.py").unlink()
        (self.play / "reset_project.py").write_text(RESET, encoding="utf-8")
        self.option(plan_driver=True)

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

    def test_stuck_asks_the_user(self):
        self.say(self.job(""), [("stuck", {"why": "the tests folder is empty"})], "Where are the tests?")
        self.assertIn("ask", [s["kind"] for s in self.plan()])


for _name in [n for n in dir(Round1) if n.startswith("test_") and n not in Drive.__dict__]:
    setattr(Drive, _name, None)                           # Round1's own tests are not run again here


if __name__ == "__main__":
    unittest.main()
