"""Jobs as flowcharts (core/workplan/jobs.py): sorting a message into a job, and the new jobs walked by the driver: answer (nothing
found -> the steps that build on it go), create (the app checks the new file; a broken one gets a fix round), change (rename)."""
import unittest
from pathlib import Path

from core.workplan import jobs
from tests.test_driver import Drive


class Sorting(unittest.TestCase):
    def test_jobs(self):
        cases = {
            "In C:\\p, the tests fail. Find out why and fix the code so all tests pass.": "fix",
            "In C:\\p, add a count() method to Shelf with a test.": "feature",
            "In C:\\p, rename the Book field loaned_to to borrower everywhere. All tests must pass.": "change",
            "Explain what by_year in shelf/report.py does. Don't change anything.": "answer",
            "Where is LOAN_DAYS set in the project?": "answer",
            "Why does overdue() in shelf/lending.py miss a book? Don't change anything.": "investigate",
            "Write a script tools/count_books.py that prints how many books there are.": "create",
            "Summarize shelf/persist.py into docs/PERSIST.md": "transform",
            "hi, how are you?": "",
            "Tell me a joke": "",
            "What is the capital of France?": "",
        }
        for message, job in cases.items():
            self.assertEqual(jobs.classify(message), job, message)

    def test_target_and_source(self):
        self.assertEqual(jobs.target("Write a script tools/count_books.py that prints it."), "tools/count_books.py")
        self.assertEqual(jobs.source("Convert docs/LENDING.md into docs/lending.html"), "docs/LENDING.md")
        self.assertEqual(jobs.target("Convert docs/LENDING.md into docs/lending.html"), "docs/lending.html")

    def test_every_job_ends_in_a_known_state(self):
        """No app step without a rule set that only names actions the driver has; every loop has a limit."""
        from core.workplan import driver
        for name, job in jobs.JOBS.items():
            for kind, title, app, rules in job["steps"]:
                for action in rules.values():
                    self.assertTrue(hasattr(driver.Driver, f"_act_{action}"), f"{name}: {action}")
                    if action == "repair":
                        self.assertIn(name, jobs.LIMITS)


class Walked(Drive):
    def fixed(self):
        for _, fix in self.fixes():
            path = Path(fix["path"])
            path.write_text(path.read_text(encoding="utf-8").replace(fix["old_text"], fix["new_text"]), encoding="utf-8")

    def test_answer_nothing_found(self):
        job = f"In {self.play}, where does the shelf send e-mails? Don't change anything."
        self.say(job, [("done", {"answer": "Nothing in the project sends e-mails."})], "Nothing sends e-mails; I looked in shelf/.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["find", "understand"])
        self.assertEqual(plan[1]["sure"], "dropped")
        self.assertIn("NOTHING WAS FOUND", self.note(1))
        self.assertNotIn("edit_file", self.offered(0))

    def test_answer_walked(self):
        job = f"In {self.play}, explain what by_year in shelf/report.py does. Don't change anything."
        self.say(job, [("done", {"answer": "by_year groups books by year.", "items": [{"file": self.p("shelf", "report.py"), "line": 12, "what": "by_year"}]})],
                 [("done", {"answer": "It counts books per year and sorts by count."})], "It counts books per year.")
        plan = self.plan()
        self.assertEqual([(s["kind"], s["sure"] != "dropped") for s in plan], [("find", True), ("understand", True)])
        self.assertTrue(all(s["done"] for s in plan))

    def test_create_checks_the_file_and_repairs_it(self):
        self.fixed()
        job = f"In {self.play}, write a script tools/count_books.py that prints how many books a new Shelf has."
        self.say(job,
                 [("done", {"answer": "Shelf is in shelf/store.py.", "items": [{"file": self.p("shelf", "store.py"), "line": 7, "what": "class Shelf"}]})],
                 [("write_file", {"path": self.p("tools", "count_books.py"), "content": "from shelf import Shelf\nprint(len(Shelf().books)\n"})],
                 [("done", {"answer": "tools/count_books.py"})],
                 [("edit_file", {"path": self.p("tools", "count_books.py"), "old_text": "books)\n", "new_text": "books))\n"})],
                 [("done", {"answer": "Closed the bracket."})],
                 "Wrote tools/count_books.py.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["find", "write", "check", "change", "check"])
        self.assertTrue(all(s["done"] for s in plan))
        self.assertIn("does not compile", plan[2]["answer"])
        self.assertIn("there, compiles", plan[4]["answer"])

    def test_change_runs_the_tests(self):
        self.fixed()
        job = f"In {self.play}, rename the Shelf method tagged to with_tag everywhere. All tests must pass."
        store = self.p("shelf", "store.py")
        self.say(job,
                 [("done", {"answer": "tagged is defined in store.py.", "items": [{"file": store, "line": 25, "what": "def tagged"}]})],
                 [("edit_file", {"path": store, "old_text": "def tagged(", "new_text": "def with_tag("})],
                 [("done", {"answer": "Renamed."})],
                 "Renamed tagged to with_tag.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan][:3], ["find", "change", "check"])
        self.assertTrue(plan[2]["done"])
        self.assertIn("Ran", plan[2]["answer"])


for _name in [n for n in dir(Drive) if n.startswith("test_") and n not in Walked.__dict__]:
    setattr(Walked, _name, None)


if __name__ == "__main__":
    unittest.main()
