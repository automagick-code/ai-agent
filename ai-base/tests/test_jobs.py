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


class Picking(unittest.TestCase):
    def test_the_model_picks_only_listed_jobs(self):
        seen = {}

        def ask(question, shape, system):
            seen["q"] = question
            return {"job": "investigate"}
        self.assertEqual(jobs.pick(ask, "The shelf report looks odd lately, can you look into it?"), "investigate")
        self.assertIn("- answer:", seen["q"])
        self.assertIn("- none:", seen["q"])
        self.assertEqual(jobs.pick(lambda q, s, y: {"job": "dance"}, "x"), "")
        self.assertEqual(jobs.pick(lambda q, s, y: {"job": "none"}, "x"), "")

        def broken(q, s, y):
            raise RuntimeError("no model")
        self.assertEqual(jobs.pick(broken, "x"), "")


class Recipes(unittest.TestCase):
    def test_split_only_when_it_is_really_two_jobs(self):
        self.assertEqual([j for j, _ in jobs.recipe("In C:\\p, find out why loading loses the date, then fix it.")], ["investigate", "fix"])
        self.assertEqual([j for j, _ in jobs.recipe("In C:\\p, explain how saving works, then summarize shelf/persist.py into docs/P.md.")],
                         ["answer", "transform"])
        self.assertEqual(jobs.recipe("In C:\\p, a user says X is wrong. Find the cause, add a test that shows it, then fix it."), [])
        self.assertEqual(jobs.recipe("In C:\\p, the tests fail. Find out why and fix the code. Afterward, reset this project."), [])
        three = jobs.recipe("In C:\\p, find out where the loan period is set, then change it to 21 days everywhere, then write docs/LOANS.md about it.")
        self.assertEqual([j for j, _ in three], ["investigate", "change", "create"])
        part = jobs.recipe("In C:\\p, find out why loading loses the date, then fix it.")[1][1]
        self.assertTrue(part.startswith("In C:\\p,"))                     # the place is carried into the later job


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

    def test_look_is_the_find_move(self):
        job = f"In {self.play}, where is by_year defined? Don't change anything."
        self.say(job, [("look", {"words": ["by_year"]})],
                 [("done", {"answer": "In report.py.", "items": [{"file": self.p("shelf", "report.py"), "line": 12, "what": "by_year"}]})], "stop")
        first = self.offered(0)
        self.assertIn("look", first)
        self.assertNotIn("list_folder", first)
        self.assertNotIn("search_files", first)
        said = " ".join(self.tool_answers(1))
        self.assertIn("FOUND", said)
        self.assertIn("shelf/report.py:", said)
        self.assertIn("call 1 look by_year", self.note(1))

    def test_look_stays_in_allowed_folders(self):
        import json
        path = Path(self.base) / "config" / "settings.json"
        st = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        st["folders"], st["any_folder"] = ["/nowhere/else"], False
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(st), encoding="utf-8")
        job = f"In {self.play}, where is by_year defined? Don't change anything."
        self.say(job, [("look", {"words": ["by_year"]})], "stop")
        self.assertIn("not one of the folders", " ".join(self.tool_answers(1)))

    def test_recipe_investigate_then_fix(self):
        job = f"In {self.play}, find out why by_year in shelf/report.py gives the years in the wrong order, then fix it."
        report = self.p("shelf", "report.py")
        self.say(job,
                 [("done", {"answer": "by_year sorts by count.", "items": [{"file": report, "line": 12, "what": "sorts by count"}]})],
                 [("done", {"answer": "sorted(..., key=kv[1]) orders by count, not year."})],
                 "stop")
        plan = self.plan()
        kinds = [s["kind"] for s in plan]
        self.assertEqual(kinds[:3], ["check", "find", "understand"])          # investigate (tests? kept: the project has tests)
        self.assertEqual(kinds[3:], ["check", "change", "check"])           # fix, without a second find
        note = self.note(1)
        self.assertIn("THIS JOB: 1 of 2 (investigate)", note)
        self.assertIn("AFTER THIS JOB: job 2 (fix)", note)
        self.assertIn("-- job 2 of 2: fix", note)

    def test_second_failed_fix_round_investigates_first(self):
        self.say(self.job(""), [self.found()], self.fixes()[:1], [("done", {"answer": "Fixed one."})],
                 self.fixes()[1:2], [("done", {"answer": "Fixed another."})], "stop")
        kinds = [s["kind"] for s in self.plan()]
        self.assertIn("understand", kinds)
        self.assertLess(kinds.index("understand"), len(kinds) - 2)

    def test_the_file_a_job_makes_is_not_missing(self):
        """Bench 004 summarize: docs/PERSIST.md (the output) was taken for a missing file and the job became one ask step."""
        job = f"In {self.play}, summarize shelf/report.py into docs/REPORT.md for a new team member."
        self.say(job, "stop")
        self.assertEqual([s["kind"] for s in self.plan()], ["find", "write", "check"])

    def test_operate_with_the_projects_own_commands(self):
        """The pretend PC (ops/ops.py, round6): status, decide, act with project_command + args, status again. Nothing real installed."""
        import json
        from tasks import reset_playground
        (self.play / "ops").mkdir()
        (self.play / "ops" / "ops.py").write_text(reset_playground.OPS, encoding="utf-8")
        (self.play / "ops" / "env.json").write_text(reset_playground.ENV, encoding="utf-8")
        job = f"In {self.play}, install requests on the pretend PC and set log_level to debug."
        self.assertEqual(jobs.classify(job), "operate")
        self.say(job,
                 [("done", {"answer": "install requests; set log_level debug"})],
                 [("project_command", {"name": "install", "args": ["requests;", "rm"]}),
                  ("project_command", {"name": "install", "args": ["requests"]}),
                  ("project_command", {"name": "set", "args": ["log_level", "debug"]})],
                 [("done", {"answer": "Installed requests, set log_level to debug."})],
                 "Done: requests is installed and log_level is debug.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["check", "decide", "change", "check"])
        self.assertTrue(all(s["done"] for s in plan))
        env = json.loads((self.play / "ops" / "env.json").read_text(encoding="utf-8"))
        self.assertEqual(env["installed"]["requests"], "2.32.3")
        self.assertEqual(env["settings"]["log_level"], "debug")
        self.assertIn("only plain words", " ".join(self.tool_answers(2)))
        self.assertIn("project_command", self.offered(1))

    def test_change_after_a_stuck_find_is_not_blocked(self):
        """Bench 016 rename r1: the find step ended with stuck (nothing kept), and the old rails rule refused 16 edits in the change step."""
        self.fixed()
        store = self.p("shelf", "store.py")
        job = f"In {self.play}, rename the Shelf method tagged to with_tag everywhere. All tests must pass."
        self.say(job, [("stuck", {"why": "I cannot find a JSON file"})], [("done", {"answer": "Go on without it."})],
                 "Should I go on without the JSON file?")
        self.assertIn("asks the USER", " ".join(self.tool_answers(2)))
        self.say("Yes, go on.", [("edit_file", {"path": store, "old_text": "def tagged(", "new_text": "def with_tag("})], "stop")
        self.assertNotIn("nothing is kept yet", " ".join(self.tool_answers(-1)))
        self.assertIn("def with_tag(", Path(store).read_text(encoding="utf-8"))

    def test_reading_a_folder_lists_it(self):
        job = f"In {self.play}, where is by_year defined? Don't change anything."
        self.say(job, [("read_file", {"path": str(self.play / "shelf")})], "stop")
        said = " ".join(self.tool_answers(1))
        self.assertIn("holds:", said)
        self.assertNotIn("list_folder", said)

    def test_analyze_computes_with_table(self):
        (self.play / "data").mkdir()
        (self.play / "data" / "loans.csv").write_text("title,person,days_out\nDune,Ann,10\nDune,Bob,20\nEmma,Ann,6\n", encoding="utf-8")
        job = f"In {self.play}, in the data file data/loans.csv, who borrowed the most books and what is the average days_out?"
        self.assertEqual(jobs.classify(job), "analyze")
        self.say(job,
                 [("done", {"answer": "data/loans.csv: title, person, days_out.", "items": [{"file": self.p("data", "loans.csv"), "line": 1, "what": "columns"}]})],
                 [("table", {"file": "data/loans.csv", "group_by": "person"}), ("table", {"file": "data/loans.csv", "op": "avg", "col": "days_out"})],
                 [("done", {"answer": "Ann borrowed most (2); average days_out is 12."})], "Ann, 12 days.")
        said = " ".join(self.tool_answers(2))
        self.assertIn("Ann: 2", said)
        self.assertIn("(all rows): 12", said)
        self.assertIn("table", self.offered(1))
        self.assertTrue(all(s["done"] for s in self.plan()))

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
