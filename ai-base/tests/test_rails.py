"""The rails (12-17, round 1): every look is reported and checked, the app keeps commands and changes, ticks change and check steps,
and the model cannot jump ahead. The playground job of round 1 replayed, with the wrong moves the real model made."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from core import agent_tools, shell
from core.workplan import rails
from tests import shelf_source
from tests.test_workplan import World

STEPS = [("find", "Find the playground folder and the test files and the code they test"),
         ("check", "Run the tests in the playground folder to see which ones fail"),
         ("understand", "Work out what bug in the code causes each failure"),
         ("change", "Fix the code so all tests pass without changing the tests"),
         ("check", "Run the tests again to confirm they all pass")]
JOB = "In the playground folder, the tests fail. Find out why and fix the code so all tests pass. Don't change the tests. Tell me what each bug was."


class Round1(World):
    def setUp(self):
        super().setUp()
        self.play = self.root / "playground"
        shelf_source.make(self.play)
        self.originals = {p.name: p.read_text(encoding="utf-8") for p in (self.play / "shelf").glob("*.py")}

    def fake_run(self, command, cwd, *a, **k):
        done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=self.play, capture_output=True, text=True)
        out = done.stdout + done.stderr
        if done.returncode:
            raise ValueError(f"exit code {done.returncode}\n{out}")
        return shell.Said(out)

    def say(self, *a, **k):
        with mock.patch.object(agent_tools.shell, "run", self.fake_run):
            return super().say(*a, "stop.", "stop.", "stop.", **k)

    def p(self, *parts):
        return str(self.play.joinpath(*parts))

    def tool_answers(self, at=-1):
        return [m["content"] for m in self.sent[at]["messages"] if m["role"] == "tool"]

    def fixes(self):
        return [("edit_file", {"goal": "ISBN-10 may end in X", "path": self.p("shelf", "books.py"),
                               "old_text": "        if not digits.isdigit():\n            return False\n        total = sum((10 - i) * int(d) for i, d in enumerate(digits))",
                               "new_text": "        if not (digits[:9].isdigit() and (digits[9].isdigit() or digits[9] in 'xX')):\n            return False\n"
                                           "        total = sum((10 - i) * (10 if d in 'xX' else int(d)) for i, d in enumerate(digits))"}),
                ("edit_file", {"goal": "years in order", "path": self.p("shelf", "report.py"), "old_text": "key=lambda kv: kv[1]", "new_text": "key=lambda kv: kv[0]"}),
                ("edit_file", {"goal": "any case", "path": self.p("shelf", "store.py"), "old_text": "if name in b.author]", "new_text": "if name.lower() in b.author.lower()]"}),
                ("edit_file", {"goal": "missing gives False", "path": self.p("shelf", "store.py"), "old_text": "        del self.books[title]\n        return True",
                               "new_text": "        if title not in self.books:\n            return False\n        del self.books[title]\n        return True"})]

    def test_a_wrong_no_is_sent_back_by_the_app_check(self):
        self.steps = STEPS
        self.say(JOB, [("list_folder", {"goal": "find the playground folder", "path": str(self.root)})],
                 [("report", {"results": [{"call": 1, "found": "no", "note": "not there"}]})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "1", "note": "playground/ is the folder"}]})], "stop here")
        said = self.tool_answers(2)[-1]
        self.assertIn("looks like the playground you were looking for", said)
        self.assertIn("NOT RUN", said)

    def test_lines_that_are_not_there_are_refused(self):
        self.steps = STEPS
        self.say(JOB, [("read_file", {"goal": "read books.py", "path": self.p("shelf", "books.py")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "300-310", "note": "isbn_ok"}]})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "12-14", "note": "isbn_ok refuses a final X"}]})], "stop here")
        self.assertIn("lines 300-310 are not in its answer", self.tool_answers(2)[-1])
        self.assertIn("12|             return False", self.text(3))         # copied by the app, exactly

    def test_nothing_runs_before_the_report(self):
        self.steps = STEPS
        self.say(JOB, [("read_file", {"goal": "read books.py", "path": self.p("shelf", "books.py")}), ("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})],
                 [("read_file", {"goal": "read report.py", "path": self.p("shelf", "report.py")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "12-14", "note": "no X allowed"}, {"call": 2, "found": "yes", "lines": "15-17", "note": "del raises"}]})],
                 "stop here")
        self.assertIn("first report what call 1-2 showed", self.tool_answers(2)[-1])
        self.assertEqual(self.sent[1]["tool_choice"]["function"]["name"], "report")
        last = self.text(3)
        self.assertNotIn("One book, and checking ISBN numbers", last)                  # the full answers are gone
        self.assertIn("no X allowed", last)

    def test_not_found_means_replan_first(self):
        self.steps = STEPS
        self.say(JOB, [("search_files", {"goal": "find where loans are", "text": "lend", "path": self.p()})],
                 [("report", {"results": [{"call": 1, "found": "no"}]})],
                 [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})],
                 [("change_plan", {"why": "no lending code; look at store.py instead"})],
                 [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})], "stop here")
        self.assertIn("Before any other tool: change_plan", self.tool_answers(3)[-1])
        self.assertIn("[read_file, call", self.tool_answers(5)[-1])
        self.assertIn("nothing valid found", self.text(4))

    def test_round_1_on_rails(self):
        self.steps = STEPS
        run = ("run_command", {"goal": "see which tests fail", "command": "..\\python3152\\python.exe -m unittest discover -s tests -t .", "cwd": self.p()})
        reads = [("read_file", {"goal": f"read {n}", "path": self.p("shelf", n)}) for n in ("books.py", "store.py", "report.py")]
        fixes = self.fixes()
        said = self.say(JOB,
                        [("list_folder", {"goal": "find the playground folder", "path": str(self.root)})],                                   # 1
                        [("report", {"results": [{"call": 1, "found": "yes", "lines": "1", "note": "playground/"}]})],                       # 2
                        [*reads],                                                                                                            # 3-5
                        [("report", {"answered": True, "results": [                                                                          # 6
                            {"call": 3, "found": "yes", "lines": "12-14", "note": "isbn_ok: ISBN-10 must be all digits, so a final X fails"},
                            {"call": 4, "found": "yes", "lines": "15-23", "note": "remove() does del without a check; by_author compares case-sensitively"},
                            {"call": 5, "found": "yes", "lines": "14", "note": "by_year sorts by kv[1], the count"}]})],
                        [fixes[0]],                                                                                                          # 7: too early, refused
                        [run],                                                                                                               # 8: fails, kept, step 2 ticked
                        [("step_done", {"answer": "4 bugs: X in ISBN-10, remove() raises KeyError, by_author case-sensitive, by_year sorted by count."})],  # 9
                        fixes,                                                                                                               # 10-13
                        [run],                                                                                                               # 14: passes, ticks 4 and 5
                        "Fixed 4 bugs.")
        self.assertEqual(self.left, ["stop."] * 3)
        self.assertIn("files are changed only in a change step", self.tool_answers(5)[-1])
        self.assertIn("TO FINISH IT:", self.tool_answers(5)[-1])
        steps = self.plan()
        self.assertTrue(all(s["done"] for s in steps), [(s["n"], s["done"]) for s in steps])
        self.assertIn("FAIL: test_isbn10_with_x", steps[1]["answer"])                       # what failed, kept by the app
        self.assertIn("was:", steps[3]["answer"])                                           # what it was, and the fix
        self.assertIn("now:", steps[3]["answer"])
        self.assertIn("worked", steps[4]["answer"])
        self.assertEqual(steps[1]["sure"], "high")
        for name, text in self.originals.items():                                           # nothing was put back and forth
            if name != "__init__.py":
                self.assertNotEqual(text, (self.play / "shelf" / name).read_text(encoding="utf-8"), name)
        done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=self.play, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])

    def test_a_failing_check_after_a_change_means_undo_or_find_out(self):
        self.steps = [STEPS[0], STEPS[3], STEPS[4]]
        run = ("run_command", {"goal": "confirm", "command": "python -m unittest", "cwd": self.p()})
        self.say(JOB, [("read_file", {"goal": "read report.py", "path": self.p("shelf", "report.py")})],
                 [("report", {"answered": True, "results": [{"call": 1, "found": "yes", "lines": "14", "note": "by_year sorts by kv[1]"}]})],
                 [self.fixes()[1]], [run],
                 [("read_file", {"goal": "look again", "path": self.p("shelf", "store.py")})],
                 [("change_plan", {"why": "three more bugs; fix them too", "add": ["find: why the store tests fail"]})], "stop here")
        self.assertIn("The run after your change failed", self.tool_answers(5)[-1])
        self.assertFalse(self.plan()[2]["done"])


class Pieces(unittest.TestCase):
    def test_what_a_call_looks_for(self):
        self.assertEqual(rails.names("Find the playground folder"), {"playground"})
        self.assertIn("store.py", rails.names("read store.py to see remove()"))
        self.assertEqual(rails.seen("playground", "No matches for \"playground\""), "")

    def test_a_test_run_keeps_what_failed(self):
        raw = "x\n" * 30 + "FAIL: test_a (t.T)\nAssertionError: 1 != 2\nRan 9 tests in 0.01s\nFAILED (failures=1)"
        kept = rails.run_note("python -m unittest", False, raw)
        self.assertIn("FAIL: test_a", kept)
        self.assertIn("FAILED (failures=1)", kept)
        self.assertNotIn("x\nx", kept)


if __name__ == "__main__":
    unittest.main()
