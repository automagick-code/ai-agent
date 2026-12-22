"""The stand-in for the model (tasks/standin.py): the real app, a scripted model, a private copy of everything. Each session takes 1-2 seconds."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from tasks import standin, standin_policies

PROJECT = {"match": "Which project", "json": {"project": "playground", "job": 0, "sure": True}}


def script(*chat, job="feature"):
    return {"chat": list(chat), "asks": [PROJECT, {"match": "job type", "json": {"job": job}}]}


FIX = [["edit_file", {"path": "shelf/persist.py", "old_text": 'b.loan_date.strftime("%Y-%d-%m")', "new_text": "b.loan_date.isoformat()"}],
       ["done", {"answer": "save() writes the date with isoformat() now."}]]
FOUND = [["look", {"names": ["shelf/persist.py"]}],
         ["done", {"answer": "save() swaps day and month (%Y-%d-%m).", "items": [{"file": "shelf/persist.py", "line": 17, "what": "%Y-%d-%m"}]}]]
TEST = ("import tempfile\nimport unittest\nfrom datetime import date\nfrom pathlib import Path\n\nfrom shelf import Book, Shelf\nfrom shelf.lending import lend\n"
        "from shelf.persist import load, save\n\n\nclass T(unittest.TestCase):\n    def test_date(self):\n        s = Shelf()\n        s.add(Book('Dune', 'x', 1))\n"
        "        lend(s, 'Dune', 'Ann', date(2026, 3, 1))\n        with tempfile.TemporaryDirectory() as tmp:\n            save(s, Path(tmp) / 'a')\n"
        "            self.assertEqual(load(Path(tmp) / 'a').books['Dune'].loan_date, date(2026, 3, 1))\n")
HUNT = script(FOUND, [["write_file", {"path": "tests/test_date.py", "content": TEST}], ["done", {"answer": "Wrote tests/test_date.py."}]], FIX,
              "The day and month were swapped: %Y-%d-%m.")


class Works(unittest.TestCase):
    def test_a_bench_test_goes_through_and_is_scored(self):
        got = standin.play(test="bug_hunt", policy=HUNT)
        self.assertEqual(got["error"], "")
        self.assertTrue(got["checks"] and all(got["checks"].values()), got["checks"])
        self.assertEqual(got["files"], {"shelf/persist.py": "changed", "tests/test_date.py": "new"})
        self.assertEqual([s["kind"] for s in got["steps"]], ["check", "find", "write", "change", "check"])
        self.assertEqual(got["suspect"], [])
        self.assertIn("WHEN DONE: call done", got["prompts"][1])
        self.assertIn("as last time)", got["prompts"][3])                # later prompts show only what is new

    def test_a_helper_answers_by_file_in_two_sessions_at_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            message = "In {PLAY}, how many days can a book be out? Don't change any files."
            both = [standin.make(root=Path(tmp), message=message) for _ in range(2)]
            try:
                self.assertNotEqual(both[0], both[1])
                for s in both:
                    for said in FOUND_ANSWER:
                        text = standin.upcoming(s, wait=60)
                        while "a question of the app" in text:
                            self.assertEqual(standin.answer(s, json.dumps({"json": PROJECT["json"]})), "")
                            text = standin.upcoming(s, wait=60)
                        self.assertIn("request", text)
                        self.assertEqual(standin.answer(s, said), "")
                for s in both:
                    self.assertIn("14 days", standin.upcoming(s, wait=60))
                    self.assertIn("THE RUN HAS ENDED", standin.upcoming(s, wait=5))
                    self.assertEqual(standin.read(s / "end.json")["files"], {})
            finally:
                for s in both:
                    standin.stop(s)
                for _ in range(50):                                      # Windows lets go of a stopped program's files a moment later
                    if not any(standin.alive(s) for s in both):
                        break
                    time.sleep(0.1)

    def test_no_habit_runs_for_ever(self):
        for habit in ("repeat", "text_calls"):
            got = standin.play(test="ask_where", policy=f"bad:{habit}")
            self.assertFalse(got["runaway"], habit)
            self.assertLess(got["turns"], 30, habit)

    def test_replies_in_any_shape(self):
        want = [{"name": "look", "arguments": {"path": "/p/a"}}]
        for reply in ([["look", {"path": "{PLAY}/a"}]], {"calls": [["look", {"path": "{PLAY}/a"}]]}, {"tool_calls": [{"name": "look", "arguments": {"path": "{PLAY}/a"}}]}):
            self.assertEqual(standin.tidy(reply, "/p")["tool_calls"], want)
        self.assertEqual(standin.tidy("hello", "/p")["content"], "hello")
        shape = {"type": "object", "properties": {"a": {"type": "string", "enum": ["x", "y"]}, "b": {"type": "array"}, "c": {"type": "boolean"}}}
        self.assertEqual(standin_policies.blank(shape), {"a": "x", "b": [], "c": False})


FOUND_ANSWER = ['[["look", {"words": ["LOAN_DAYS"]}], ["done", {"answer": "14 days", "items": [{"file": "shelf/lending.py", "line": 8, "what": "LOAN_DAYS = 14"}]}]]',
                '[["done", {"answer": "14 days: LOAN_DAYS in shelf/lending.py line 8."}]]', "14 days (LOAN_DAYS in shelf/lending.py)."]


class Fixed(unittest.TestCase):
    """App bugs found with the stand-in on 12-21, each with the session that showed it."""

    def test_done_without_a_change_is_never_sure(self):
        """The model says "done" three times on the write and the change step: the app took both as done, high, and named no gap."""
        got = standin.play(test="bug_hunt", policy="bad:early")
        self.assertFalse([s["title"] for s in got["steps"] if s["kind"] in ("write", "change") and s["done"] and s["sure"] == "high"])
        self.assertRegex(got["shown"], "(?i)not verified|not finished|no file")

    def test_a_new_test_must_fail_before_the_fix(self):
        """The test passed on the broken code; after the fix it failed; the model took the fix back; the app reported a success."""
        wrong = TEST.replace("date(2026, 3, 1))\n", "date(2026, 1, 3))\n").replace("lend(s, 'Dune', 'Ann', date(2026, 1, 3))", "lend(s, 'Dune', 'Ann', date(2026, 3, 1))")
        back = [["edit_file", {"path": "shelf/persist.py", "old_text": "b.loan_date.isoformat()", "new_text": 'b.loan_date.strftime("%Y-%d-%m")'}],
                ["done", {"answer": "The test passes again."}]]
        got = standin.play(test="bug_hunt", policy=script(FOUND, [["write_file", {"path": "tests/test_date.py", "content": wrong}],
                                                                 ["done", {"answer": "Wrote tests/test_date.py."}]], FIX, back, "Fixed."))
        self.assertTrue(any("passes" in p and "test_date" in p for p in got["prompts"][3:4]), "the app did not say the new test passes already")
        self.assertNotIn("Files changed: tests/test_date.py, shelf/persist.py", got["shown"])

    def test_every_file_asked_for_has_a_step(self):
        """Only the first document of a feature request got a step; the others were dropped without a word."""
        look = [["look", {"names": ["shelf/store.py"]}], ["done", {"answer": "Shelf is in shelf/store.py", "items": [{"file": "shelf/store.py", "line": 7, "what": "Shelf"}]}]]
        got = standin.play(message="In {PLAY}, add a method Shelf.titles() that returns all titles sorted, plus document it in docs/SHELF.md and put a line "
                                   "about it in CHANGELOG.md.", policy=script(look))
        plan = " ".join(s["title"] for s in got["steps"])
        self.assertIn("SHELF.md", plan)
        self.assertIn("CHANGELOG.md", plan)

    def test_a_fix_with_more_work_behind_it_has_steps_for_it(self):
        got = standin.play(message="In {PLAY}, fix overdue() so a book is overdue after more than 14 days, add a test for exactly 14 days, then write README.md "
                                   "with the program's output.", policy=script(job="fix"))
        plan = " ".join(s["title"] for s in got["steps"])
        self.assertIn("README.md", plan)
        self.assertIn("write", [s["kind"] for s in got["steps"]])

    def test_written_tool_calls_are_not_shown_and_are_named(self):
        got = standin.play(test="ask_where", policy="bad:text_calls")
        self.assertNotIn("<tool_call>", got["shown"])
        self.assertTrue(any("as text in your message" in p for p in got["prompts"]))

    def test_a_settings_job_speaks_of_settings_and_shows_no_change_after_it_is_made(self):
        got = standin.play(test="app_setting", policy=script("I will do it.", [["done", {"answer": "set web.gap = 9"}]], "8 -> 9. OK?", "Done."))
        self.assertTrue(all(got["checks"].values()), got["checks"])
        self.assertNotIn("files, functions, tests", "\n".join(p.split("--- tools offered")[0] for p in got["prompts"]))
        self.assertNotIn("9 -> 9", "\n".join(got["prompts"]))

    def test_a_new_script_is_started_not_only_compiled(self):
        """"import shelf" fails when tools/x.py is run from the project folder; the app said: there, compiles."""
        code = "import sys\n\nfrom shelf.persist import load\n\nprint(load(sys.argv[1]).books)\n"
        look = [["look", {"names": ["shelf/persist.py"]}], ["done", {"answer": "load(path)", "items": [{"file": "shelf/persist.py", "line": 22, "what": "load"}]}]]
        got = standin.play(test="make_script", policy=script(look, [["write_file", {"path": "tools/overdue_report.py", "content": code}],
                                                                   ["done", {"answer": "Wrote tools/overdue_report.py."}]], "Written.", job="create"))
        self.assertIn("ModuleNotFoundError", "\n".join(got["prompts"]))


if __name__ == "__main__":
    unittest.main()
