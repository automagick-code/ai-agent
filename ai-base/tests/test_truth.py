"""What the driver checks about the model's word (core/workplan/truth.py and its helpers). The cases are from stand-in sessions of 12-21."""
import tempfile
import unittest
from pathlib import Path

from core import projcmds
from core.workplan import already, asks, clauses, flows, followup, jobs, samples, trials
from tests.test_driver import Drive

IN = "In /p/play, "


class Words(unittest.TestCase):
    def test_every_change_asked_for_is_found_and_one_job_stays_one(self):
        two = IN + "add a function due_date(book) to shelf/lending.py, use it in overdue(), explain it in the README and bump the version to 1.1 in shelf/__init__.py."
        self.assertEqual(clauses.extras(two, "feature", jobs.classify), ["bump the version to 1.1 in shelf/__init__.py"])
        self.assertEqual(asks.files(two), ["README.md"])
        for one in ("a user says X is wrong. Find the cause, add a test that shows it, then fix it.",
                    "the tests fail. Find out why and fix the code so all tests pass. Don't change the tests. Afterward, reset this project.",
                    "change the loan period to 21 days and make sure all tests pass",
                    "add a field pages to Book, save and load it in persist.py, update the tests accordingly."):
            self.assertEqual(clauses.extras(IN + one, jobs.classify(IN + one), jobs.classify), [], one)
        titles = [t for _, t, *_ in jobs.steps("change", IN + "rename by_author to books_by and also change the loan period to 21 days.")]
        self.assertIn("Also asked for: change the loan period to 21 days", titles)

    def test_code_next_to_a_document_is_not_only_a_document(self):
        self.assertEqual(jobs.classify(IN + "add lending: lend(title, person), give_back(title). Write docs/LENDING.md."), "feature")
        self.assertEqual(jobs.classify(IN + "write a short overview of the project. Put it in docs/OVERVIEW.md."), "create")

    def test_which_files_are_to_be_deleted(self):
        self.assertEqual(clauses.deletes("delete shelf/report.py, nobody uses it"), ["shelf/report.py"])
        self.assertEqual(clauses.deletes("move shelf/a.py to shelf/b/a.py and fix the imports"), ["shelf/a.py"])
        self.assertEqual(clauses.deletes("remove the tags field from store.py and rename LOAN_DAYS to MAX in lending.py"), [])

    def test_already_right(self):
        for text in ("overdue() already does what the user asks, so there is no code to fix.", "Nothing to change: the limit is 14.", "It is correct as it is."):
            self.assertTrue(already.says(text), text)
        for text in ("I changed the limit to 14.", "The test already fails, but the date is wrong in save().", "Fixed the bug in store.py."):
            self.assertFalse(already.says(text), text)

    def test_a_program_that_reads_another_programs_output(self):
        for text, name in (("write a tool gpu.py that shows the GPU load using nvidia-smi, with tests", "nvidia-smi"),
                           ("build a script that parses the output of git log", "git"), ("add a function that reads ffprobe output", "ffprobe"),
                           ("fix the bug in the git repo", ""), ("commit with git", ""), ("write a tool that lists books from the shelf", "")):
            self.assertEqual(samples.program(text), name, text)
        kinds = [k for k, *_ in jobs.steps("feature", IN + "build a small tool gpu.py that parses nvidia-smi output, with tests")]
        self.assertEqual(kinds[:3], ["find", "check", "decide"])
        self.assertEqual(samples.body("[run_command, call 3: WORKED]\ngit version 2.43.0\nexit code 0\n[Files: none]"), "git version 2.43.0")

    def test_follow_ups(self):
        for text in ("undo that", "put it back to how it was", "actually forget that, put it back to how it was", "no, change it back please", "revert"):
            self.assertTrue(followup.wants_back(text), text)
        for text in ("add undo support to the editor", "give the book back to Ann in the test", "put it back but rename it to x", "switch back to dark mode", "change it back to 14 days", "how does give_back work?"):
            self.assertFalse(followup.wants_back(text), text)
        self.assertTrue(followup.refers("now also make it Z to A"))
        self.assertFalse(followup.refers("thanks, that is great"))
        self.assertTrue(followup.own_question("how many days can a book be lent in shelf/lending.py?", jobs.classify))
        self.assertFalse(followup.own_question("the second one, in store.py?", jobs.classify))
        self.assertNotEqual(jobs.classify("actually forget that"), "app")
        self.assertEqual(jobs.classify("forget that I like tea"), "app")

    def test_pasted_output_names_no_files_of_the_job(self):
        paste = ("In /p/play I get this, can you fix it?\n\nTraceback (most recent call last):\n  File \"C:\\x\\main.py\", line 3, in <module>\n    load('nope.json')\n"
                 "FileNotFoundError: [Errno 2] No such file or directory: 'nope.json'\n\nThe code is in store.py.")
        self.assertNotIn("nope", clauses.words(paste))
        self.assertIn("store.py", clauses.words(paste))
        self.assertEqual(jobs.classify(paste), "fix")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(flows.missing_named(paste, d), ["store.py"])

    def test_leave_the_code_alone_is_heard(self):
        m = IN + "something is wrong with remove() in store.py. Tell me why but leave the code alone."
        self.assertEqual(jobs.classify(m), "investigate")
        self.assertFalse(jobs.planner.hands_off("fix the bug but leave the tests alone"))

    def test_a_change_and_a_message_are_two_jobs(self):
        m = IN + "make overdue() ignore books lent today, then draft a short message to the team about it."
        self.assertEqual([j for j, _ in jobs.recipe(m)], ["change", "communicate"])
        self.assertEqual(jobs.recipe(IN + "draft a short message to the team about overdue(). Show me the draft first."), [])

    def test_where_is_no_problem(self):
        rows = jobs.steps("investigate", IN + "find out where the loan period is set")
        self.assertEqual([r[0] for r in rows], ["check", "find"])
        self.assertNotIn("problem", rows[1][1])
        self.assertEqual([r[0] for r in jobs.steps("investigate", IN + "find out why loading loses the date")], ["check", "find", "understand"])

    def test_names_of_failing_tests(self):
        self.assertEqual(trials.failing("ERROR: test_x (unittest.loader._FailedTest.test_x)\nFAIL: test_b (tests.test_a.A.test_b)\n"),
                         {"test_x (unittest.loader._FailedTest.test_x)": "BROKEN", "test_b (tests.test_a.A.test_b)": "FAIL"})
        self.assertEqual(trials.failing("FAILED tests/test_a.py::test_b - assert 1 == 2\nERROR tests/test_c.py - ImportError\n"), {"tests/test_a.py::test_b": "FAIL", "tests/test_c.py": "BROKEN"})
        self.assertEqual(trials.failing("ok 1 - sum\nnot ok 2 - qty\n"), {"qty": "FAIL"})


class Trials(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        (self.root / "shelf").mkdir()
        (self.root / "shelf" / "__init__.py").write_text("", encoding="utf-8")
        (self.root / "tools").mkdir()

    def script(self, text):
        path = self.root / "tools" / "x.py"
        path.write_text(text, encoding="utf-8")
        return trials.start(str(path), str(self.root))

    def test_a_script_is_started_without_letting_it_work(self):
        said = self.script("import shelf\nopen('made.txt', 'w').write('x')\n")
        self.assertIn("No module named 'shelf'", said)
        self.assertIn("parents[1]", said)
        fine = "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\nimport shelf\nopen('made.txt', 'w').write('x')\n"
        self.assertEqual(self.script(fine), "")
        self.assertIn("NameError", self.script("import argparse\n\ndef main():\n    p = argparse.ArgumentParser(prog=nmae)\n    p.parse_args()\n\nif __name__ == '__main__':\n    main()\n"))
        self.assertEqual([p.name for p in self.root.rglob("*") if p.name == "made.txt" or p.suffix == ".pyc"], [])

    def test_a_constant_nobody_reads(self):
        path = self.root / "shelf" / "fees.py"
        path.write_text("OLD = 1\nFEE_CAP = 5\nRATE = 2\n\n\ndef fee(d):\n    return d * RATE\n", encoding="utf-8")
        self.assertEqual(trials.unused(str(path), "OLD = 1\n", str(self.root)), [("FEE_CAP", 2)])
        (self.root / "tools" / "y.py").write_text("from shelf.fees import FEE_CAP\n", encoding="utf-8")
        self.assertEqual(trials.unused(str(path), "OLD = 1\n", str(self.root)), [])

    def test_tests_of_other_kinds_of_projects(self):
        (self.root / "test_flat.py").write_text("import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n", encoding="utf-8")
        ok, out = projcmds.run(projcmds.listing(self.root)["tests"])
        self.assertTrue(ok and "Ran 1 test" in out, out)


class Driven(Drive):
    """Whole jobs through the real loop (see tests/test_driver.py)."""

    def fixed(self):
        for _, fix in self.fixes():
            path = Path(fix["path"])
            path.write_text(path.read_text(encoding="utf-8").replace(fix["old_text"], fix["new_text"]), encoding="utf-8")

    def change(self, answer="done"):
        return [("done", {"answer": answer})]

    def test_already_right_drops_the_change_and_keeps_the_file(self):
        self.fixed()
        store_py = self.p("shelf", "store.py")
        found = {"answer": "by_author lowers both sides already.", "items": [{"file": store_py, "line": 21, "what": "lower()"}], "already_right": True}
        said = self.say(f"In {self.play}, fix the bug that by_author is case-sensitive, then write NOTES.md about it.", [("done", {**found, "items": []})], [("done", found)],
                        [("write_file", {"path": self.p("NOTES.md"), "content": "It ignores case.\n"})], self.change(), "Nothing had to be fixed.")
        self.assertEqual([(s["kind"], s["sure"] == "dropped") for s in self.plan()], [("check", False), ("find", False), ("change", True), ("check", False), ("write", False)])
        self.assertIn("Already right, nothing changed: step 2", said)
        self.assertNotIn("Asked for, not done", said)

    def test_already_right_is_not_believed_while_tests_fail(self):
        self.say(self.job(""), [("done", {"answer": "All of it is right.", "already_right": True, "items": [{"file": self.p("shelf", "store.py"), "line": 21, "what": "fine"}]})], "stop")
        self.assertIn("the tests fail now", " ".join(self.tool_answers(1)))
        self.assertFalse(self.plan()[1]["done"])

    def test_nothing_changed_is_said(self):
        self.fixed()
        said = self.say(f"In {self.play}, rename the Shelf method tagged to with_tag everywhere.", [("done", {"answer": "found", "items": [
            {"file": self.p("shelf", "store.py"), "line": 25, "what": "tagged"}]})], self.change("Renamed."), self.change("I renamed it."), self.change("It is renamed."), "Renamed.")
        self.assertEqual(self.plan()[1]["sure"], "unverified")
        self.assertIn("no file was changed", said)
        self.assertIn("NOT DONE OR NOT PROVEN", self.note(-1) + self.note(-2) + self.note(-3) + self.note(-4))

    def test_a_file_put_back_is_not_changed(self):
        self.fixed()
        path = self.p("shelf", "store.py")
        said = self.say(f"In {self.play}, rename the Shelf method tagged to with_tag everywhere.", [("done", {"answer": "found", "items": [{"file": path, "line": 25, "what": "tagged"}]})],
                        [("edit_file", {"path": path, "old_text": "def tagged(", "new_text": "def with_tag("}), ("edit_file", {"path": path, "old_text": "def with_tag(", "new_text": "def tagged("})],
                        self.change(), "Done.")
        self.assertIn("NOT changed: shelf/store.py", said)
        self.assertNotIn("Files changed", said)

    def test_a_place_named_only_in_words_counts(self):
        self.say(f"In {self.play}, where is by_year defined? Don't change anything.", [("done", {"answer": "by_year is defined in shelf/report.py line 9."})], "stop")
        self.assertTrue(self.plan()[0]["done"])
        self.assertFalse(self.plan()[1]["done"])
        self.assertIn("report.py line 9", self.plan()[0]["answer"])

    def test_more_asked_in_a_reply_gets_a_step(self):
        self.fixed()
        self.say(f"In {self.play}, rename the search method of Shelf to find_books.", [("stuck", {"why": "Two methods could be meant: tagged and by_author."})], "Which one, tagged or by_author?")
        self.say("tagged, and also update the README", "stop")
        self.assertIn("Write README.md as the user asked", [s["title"] for s in self.plan()])

    def test_an_empty_folder_is_said_at_once(self):
        import shutil
        shutil.rmtree(self.play)
        self.play.mkdir()
        self.say(f"In {self.play}, fix the bug in the login page.", "The folder is empty. Which one do you mean?")
        self.assertEqual([s["kind"] for s in self.plan()], ["ask"])
        self.assertIn("is empty", self.plan()[0]["title"])

    def test_only_asked_files_can_be_deleted(self):
        self.fixed()
        self.say(f"In {self.play}, delete shelf/report.py and its test.", [("done", {"answer": "found", "items": [{"file": self.p("shelf", "report.py"), "line": 1, "what": "the module"}]})],
                 [("delete", {"path": self.p("shelf", "books.py")}), ("delete", {"path": self.p("shelf", "report.py")})], "stop")
        self.assertIn("delete", self.offered(1))
        self.assertIn("did not ask to delete books.py", " ".join(self.tool_answers(2)))
        self.assertTrue(Path(self.p("shelf", "books.py")).is_file())
        self.assertFalse(Path(self.p("shelf", "report.py")).exists())

    def test_put_it_back_is_done_by_the_app(self):
        self.fixed()
        path = Path(self.p("shelf", "store.py"))
        before = path.read_bytes()
        job = f"In {self.play}, rename the Shelf method tagged to with_tag everywhere."
        self.say(job, [("done", {"answer": "found", "items": [{"file": str(path), "line": 25, "what": "tagged"}]})],
                 [("edit_file", {"path": str(path), "old_text": "def tagged(", "new_text": "def with_tag("}), ("write_file", {"path": self.p("shelf", "extra.py"), "content": "x = 1\n"})],
                 self.change(), "Renamed.")
        self.assertNotEqual(path.read_bytes(), before)
        said = self.say("no, put it back to how it was", "It is as it was.")
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(Path(self.p("shelf", "extra.py")).exists())
        self.assertIn("Put back as before the last job", said)

    def test_a_stuck_step_shows_as_stuck(self):
        from core.workplan import board
        self.say(self.job(""), [("stuck", {"why": "I cannot open the folder at all"})], "How shall I go on?")
        self.assertIn("[stuck] find", board.plan(self.plan(), None))
        self.assertIn("[stuck] find", self.note(1))

    def test_calls_have_one_number(self):
        self.say(self.job(""), [("look", {"names": ["shelf/store.py"]})], "stop")
        self.assertIn("[look, call 2:", " ".join(self.tool_answers(1)))
        self.assertIn("call 2 look", self.note(1))


for _name in [n for n in dir(Drive) if n.startswith("test_") and n not in Driven.__dict__]:
    setattr(Driven, _name, None)

class OldTests(Drive):
    def test_an_old_test_changed_to_fit_is_caught(self):
        for _, fix in self.fixes():
            path = Path(fix["path"])
            path.write_text(path.read_text(encoding="utf-8").replace(fix["old_text"], fix["new_text"]), encoding="utf-8")
        (self.play / "shelf" / "lend.py").write_text("def back(title):\n    return title\n", encoding="utf-8")
        old = "import unittest\nfrom shelf.lend import back\n\n\nclass L(unittest.TestCase):\n    def test_back(self):\n        self.assertEqual(back('a'), 'a')\n"
        (self.play / "tests" / "test_lend.py").write_text(old, encoding="utf-8")
        lend, test = self.p("shelf", "lend.py"), self.p("tests", "test_lend.py")
        self.say(f"In {self.play}, add a method so that back() in shelf/lend.py takes the date a book came back, with a test.",
                 [("done", {"answer": "back is in lend.py", "items": [{"file": lend, "line": 1, "what": "back"}]})], [("done", {"answer": "add on"})],
                 [("write_file", {"path": lend, "content": "def back(title, on):\n    return title\n"})], [("done", {"answer": "added on"})],
                 [("write_file", {"path": test, "content": old.replace("back('a')", "back('a', 1)")})], [("done", {"answer": "test changed"})],
                 [("write_file", {"path": lend, "content": "def back(title, on=None):\n    return title\n"})], [("done", {"answer": "on has a default now"})], "Done.")
        checks = [s for s in self.plan() if s["kind"] == "check"]
        self.assertIn("THE OLD TESTS FAIL", str(checks[0]["answer"]), [(s["kind"], s["title"][:60]) for s in self.plan()])
        self.assertNotIn("THE OLD TESTS FAIL", str(checks[1]["answer"]))
        self.assertTrue(all(s["done"] for s in self.plan()))


class Doubt(unittest.TestCase):
    def test_an_extra_check_stops_a_job_only_once(self):
        from core.workplan import truth

        class Plan(truth.Truth):
            st: dict = {}

            def _dstate(self):
                return self.st

            def _dsave(self, st):
                self.st = st
        plan, out = Plan(), "Ran 18 tests in 0.01s\n\nOK\nexit code 0\nSTART CHECK FAILED: python a.py does not start: x"
        self.assertFalse(plan._doubt("tests", False, out)[0])
        ok, said = plan._doubt("tests", False, out)
        self.assertTrue(ok)
        self.assertIn("may be wrong", said)
        self.assertNotIn(truth.START, said)
        bad = "FAIL: test_a (t.T.test_a)\nFAILED (failures=1)\nexit code 1\nSTART CHECK FAILED: x"
        self.assertFalse(plan._doubt("tests", False, bad)[0])                 # real tests that fail are never doubted


class PortablePython(unittest.TestCase):
    def test_the_check_never_blames_python_itself(self):
        """12-21 task habits: "No module named 'argparse'" from the check's own mistake; the model spent 20 minutes taking imports out of right code."""
        import tempfile
        from pathlib import Path
        from unittest import mock
        from core.workplan import trials
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "habits.py"
            script.write_text("import argparse\nimport csv\nimport helper\n", encoding="utf-8")
            (Path(d) / "helper.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(trials.start(str(script), d), "")
            with mock.patch.object(trials, "_run", lambda *a: "ModuleNotFoundError: No module named 'argparse'"):
                self.assertEqual(trials.start(str(script), d), "")
            with mock.patch.object(trials, "_run", lambda *a: "ModuleNotFoundError: No module named 'numpy'"):
                self.assertIn("numpy", trials.start(str(script), d))
        with mock.patch.object(trials, "_run") as ran, tempfile.TemporaryDirectory() as d:      # the library stays where it is on the path
            seen = []
            ran.side_effect = lambda args, root, folder: seen.append(Path(args[0]).read_text(encoding="utf-8")) or ""
            (Path(d) / "a.py").write_text("import csv\n", encoding="utf-8")
            trials.start(str(Path(d) / "a.py"), d)
            self.assertNotIn("sys.path[0] =", seen[0].replace("sys.path[0] ==", ""))


if __name__ == "__main__":
    unittest.main()
