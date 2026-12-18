"""Run 2 on rails (12-18): what confused the model, replayed. The model must always know where it is, what closes the step, what it did."""
import unittest

import core  # noqa: F401  (puts agent_memory on the path)

from agent_memory import db
from core import items
from tests.test_rails import JOB, Round1

SHORT_PLAN = [("find", "Locate the playground folder and run the tests to see which fail"), ("understand", "Read the failing tests and the code to see why")]
RUN = ("run_command", {"goal": "run the tests", "command": "..\\python3152\\python.exe -m unittest discover -s tests -t .", "cwd": ""})


class Run2(Round1):
    def run_cmd(self, goal="run the tests"):
        return ("run_command", {"goal": goal, "command": "..\\python3152\\python.exe -m unittest discover -s tests -t .", "cwd": self.p()})

    def test_a_fix_job_always_gets_a_change_and_a_check_step(self):
        self.steps = SHORT_PLAN
        self.say(JOB, "stop")
        kinds = [s["kind"] for s in self.plan()]
        self.assertEqual(kinds, ["find", "understand", "change", "check"])

    def test_the_note_says_where_it_is_what_closes_it_and_what_is_allowed(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})], "stop")
        note = self.note(1)
        for part in ("WHERE YOU ARE: step 1 of 4 (find)", "TO FINISH IT: step_done", "DONE IN THIS STEP:", "ALLOWED NOW: only report, for call 1", "NEXT: call report for call 1"):
            self.assertIn(part, note)

    def test_lines_can_be_a_piece_of_the_text(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("list_folder", {"goal": "find the playground folder", "path": str(self.root)})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "playground/", "note": "the folder is there"}]})], "stop")
        self.assertIn("Kept call 1: found, kept.", self.tool_answers(2)[-1])
        self.assertIn("playground/", self.text(2))

    def test_a_report_for_a_refused_call_and_a_second_report_are_answered_plainly(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")}), ("read_file", {"goal": "x", "path": self.p("shelf", "books.py")})],
                 [("list_folder", {"goal": "list", "path": self.p("shelf")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "15-17", "note": "del without a check"},
                                          {"call": 2, "found": "yes", "lines": "11-12", "note": "digits only"},
                                          {"call": 3, "found": "yes", "lines": "1", "note": "files"}]})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "15-17", "note": "del without a check"}]})], "stop")
        first = self.tool_answers(3)[-1]
        self.assertIn("call 3 was not run (it was refused)", first)
        self.assertIn("Kept call 1", first)
        second = self.tool_answers(4)[-1]
        self.assertIn("Nothing is waiting for a report", second)
        self.assertIn("call 1 is kept already", second)
        self.assertIn("WHERE YOU ARE", second)

    def test_refused_calls_leave_the_prompt_once_work_goes_on(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})],
                 [("list_folder", {"goal": "list", "path": self.p("shelf")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "15-17", "note": "del without a check"}]})],
                 [("read_file", {"goal": "read books.py", "path": self.p("shelf", "books.py")})], "stop")
        self.assertNotIn("[list_folder, call 2: NOT RUN]", self.text(4))

    def test_the_same_look_again_is_answered_from_what_was_kept(self):
        self.steps = SHORT_PLAN
        read = ("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})
        self.say(JOB, [read], [("report", {"answered": True, "results": [{"call": 1, "found": "yes", "lines": "15-17", "note": "remove() does del without a check"}]})],
                 [dict(read[1]) and ("read_file", {"goal": "read store.py again", "path": self.p("shelf", "store.py")})], "stop")
        said = self.tool_answers(3)[-1]
        self.assertIn("you did exactly this already in call 1 (step 1)", said)
        self.assertIn("remove() does del without a check", said)

    def test_a_confirm_step_is_not_ticked_by_an_old_listing(self):
        self.steps = [SHORT_PLAN[0], ("check", "Run the tests and confirm all pass after the fixes"), ("change", "Fix the code")]
        self.say(JOB, [("run_command", {"goal": "list the files", "command": "dir /s /b *.py", "cwd": self.p()})], "stop")
        steps = self.plan()
        self.assertFalse(steps[1]["done"])

    def test_edits_wait_for_the_change_step_even_without_one_in_the_model_plan(self):
        self.steps = SHORT_PLAN
        fix = self.fixes()[1]
        self.say(JOB, [("read_file", {"goal": "read report.py", "path": self.p("shelf", "report.py")})],
                 [("report", {"answered": True, "results": [{"call": 1, "found": "yes", "lines": "14", "note": "by_year sorts by kv[1]"}]})],
                 [fix],                                                                   # NOW is understand: refused
                 [("step_done", {"answer": "by_year sorts by the count (kv[1]) instead of the year."})],
                 [fix], [self.run_cmd()], "stop")
        self.assertIn("files are changed only in a change step", self.tool_answers(3)[-1])
        self.assertIn("kv[0]", (self.play / "shelf" / "report.py").read_text(encoding="utf-8"))

    def test_a_step_can_be_reworded_but_what_closes_it_stays(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("change_plan", {"why": "clearer", "edit": {"step": 1, "what": "Find the shelf code and the tests"}})], "stop")
        said = self.tool_answers(1)[-1]
        self.assertIn("Step 1 now reads: find: Find the shelf code and the tests", said)
        self.assertIn("what closes it stays the same", said)
        self.assertEqual(self.plan()[0]["title"], "Find the shelf code and the tests")

    def test_a_finished_fix_job_leaves_one_outcome_note_and_no_details(self):
        self.test_round_1_on_rails()
        with db.conn() as c:
            notes = [r["value"] for r in c.execute("SELECT value FROM memories WHERE source LIKE '%written by the app%'")]
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("Changed:", notes[0])
        self.assertIn("Ran 9 tests", notes[0])

    def test_decisions_and_workflow_stay_out_of_a_step(self):
        items.apply(self.base, {"op": "add", "type": "decision", "text": "Test changes in a separate folder and throw them away with git in the playground.", "keep": "project"})
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})], "stop")
        self.assertNotIn("throw them away with git", self.note(1))


if __name__ == "__main__":
    unittest.main()
