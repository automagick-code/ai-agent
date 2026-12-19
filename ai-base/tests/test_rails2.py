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
        self.say(JOB, [("read_file", {"goal": "read long.py", "path": self.p("shelf", "long.py")})], "stop")
        note = self.note(1)
        for part in ("WHERE YOU ARE: step 1 of 4 (find)", "TO FINISH IT: step_done", "DONE IN THIS STEP:", "ALLOWED NOW: only report, for call 1", "NEXT: call report for call 1"):
            self.assertIn(part, note)

    def test_lines_can_be_a_piece_of_the_text(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read long.py", "path": self.p("shelf", "long.py")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "def f7(x):", "note": "f7 is there"}]})], "stop")
        self.assertIn("Kept call 1: found, kept.", self.tool_answers(2)[-1])
        self.assertIn("25| def f7(x):", self.text(2))

    def test_a_report_for_a_refused_call_and_a_second_report_are_answered_plainly(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read long.py", "path": self.p("shelf", "long.py")}), ("read_file", {"goal": "x", "path": self.p("shelf", "books.py")})],
                 [("list_folder", {"goal": "list", "path": self.p("shelf")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "9-10", "note": "f3 adds 3"},
                                          {"call": 2, "found": "yes", "lines": "11-12", "note": "digits only"},
                                          {"call": 3, "found": "yes", "lines": "1", "note": "files"}]})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "9-10", "note": "f3 adds 3"}]})], "stop")
        first = self.tool_answers(3)[-1]
        self.assertIn("call 3 was not run (it was refused)", first)
        self.assertIn("call 2 is kept already", first)
        self.assertIn("Kept call 1", first)
        second = self.tool_answers(4)[-1]
        self.assertIn("Nothing is waiting for a report", second)
        self.assertIn("call 1 is kept already", second)
        self.assertIn("WHERE YOU ARE", second)

    def test_refused_calls_leave_the_prompt_once_work_goes_on(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read long.py", "path": self.p("shelf", "long.py")})],
                 [("list_folder", {"goal": "list", "path": self.p("shelf")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "9-10", "note": "f3 adds 3"}]})],
                 [("read_file", {"goal": "read books.py", "path": self.p("shelf", "books.py")})], "stop")
        self.assertNotIn("[list_folder, call 2: NOT RUN]", self.text(4))

    def test_the_same_look_again_is_answered_from_what_was_kept(self):
        self.steps = SHORT_PLAN
        read = ("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})
        self.say(JOB, [read], [("report", {"answered": True, "results": [{"call": 1, "found": "yes", "lines": "15-17", "note": "remove() does del without a check"}]})],
                 [dict(read[1]) and ("read_file", {"goal": "read store.py again", "path": self.p("shelf", "store.py")})], "stop")
        said = self.tool_answers(3)[-1]
        self.assertIn("(Not run again: this is the answer of call 1, step 1", said)
        self.assertIn("del self.books[title]", said)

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
                 [fix],                                                                   # NOW is understand, findings kept: the app closes it, the fix goes through
                 [self.run_cmd()], "stop")
        self.assertNotIn("files are changed only in a change step", self.tool_answers(3)[-1])
        self.assertIn("kv[0]", (self.play / "shelf" / "report.py").read_text(encoding="utf-8"))
        steps = self.plan()
        self.assertTrue(steps[1]["done"])
        self.assertIn("report.py", steps[1]["answer"])                      # the breadcrumb: what was kept and which file the fix went to
        self.assertIn("The fix sent then: edit_file", steps[1]["answer"])

    def test_without_findings_an_early_edit_is_still_refused(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [self.fixes()[1]], "stop")
        self.assertIn("files are changed only in a change step", self.tool_answers(1)[-1])

    def test_step_done_and_the_fix_in_one_batch_are_both_taken(self):
        self.steps = SHORT_PLAN
        fix = self.fixes()[1]
        self.say(JOB, [("read_file", {"goal": "read report.py", "path": self.p("shelf", "report.py")})],
                 [fix, ("step_done", {"answer": "report.py by_year sorts by count kv[1], should be the year kv[0]."})], "stop")
        self.assertIn("kv[0]", (self.play / "shelf" / "report.py").read_text(encoding="utf-8"))
        steps = self.plan()
        self.assertIn("should be the year kv[0]", steps[0]["answer"])        # the model's own words are the step result
        self.assertTrue(steps[1]["done"])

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

    # ---------- run 3 ----------
    def test_a_short_listing_is_kept_whole_whatever_the_lines_say(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("list_folder", {"goal": "list the shelf folder", "path": self.p("shelf")})], "stop")
        self.assertIn("kept whole by the app", self.text(1))
        self.assertIn("store.py", self.text(1))

    def test_a_replan_ends_with_its_step(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("list_folder", {"goal": "find the tests", "path": self.p("shelf")})],
                 [("report", {"results": [{"call": 1, "found": "partly", "note": "only the source files"}]})],
                 [("step_done", {"answer": "The source is in shelf: books.py, report.py, store.py."})],
                 [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})], "stop")
        self.assertIn("store.py: lines 1-25", self.tool_answers(4)[-1])

    def test_rewording_keeps_one_kind(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("change_plan", {"why": "clearer", "edit": {"step": 1, "what": "find: List the shelf folder"}})], "stop")
        self.assertEqual(self.plan()[0]["title"], "List the shelf folder")

    # ---------- autopilot run A ----------
    def test_an_empty_plan_is_asked_again_then_made_by_the_app(self):
        self.steps = []
        self.say(JOB, "stop")
        self.assertEqual(len([q for q in self.asked if "Split the job" in q]), 2)
        self.assertEqual([s["kind"] for s in self.plan()], ["find", "check", "understand", "change", "check"])

    def test_only_new_programs_count_as_left_running(self):
        from core import procs
        import os
        mine = os.getpid()
        self.assertNotIn(1, procs.family(mine, procs.pids() - {mine}))

    # ---------- autopilot run D ----------
    def test_a_step_with_work_is_closed_not_dropped(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})],
                 [("change_plan", {"why": "all found already", "drop": [1, 2]})], "stop")
        said = self.tool_answers(2)[-1]
        self.assertIn("Step 1 has work in it, so it was not dropped: it is closed with what was kept.", said)
        steps = self.plan()
        self.assertEqual((steps[0]["done"], steps[0]["sure"]), (True, "medium"))
        self.assertIn("del self.books[title]", steps[0]["answer"])
        self.assertEqual(steps[1]["sure"], "dropped")
        self.assertIn("2. [drop] understand", said)

    def test_closed_steps_say_so_when_dropped_again(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})],
                 [("step_done", {"answer": "remove() does del without a check."})],
                 [("change_plan", {"why": "reset", "drop": [1]})], "stop")
        self.assertIn("Step 1 is already closed (done): nothing to drop.", self.tool_answers(3)[-1])

    def test_an_early_edit_with_findings_goes_through(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("read_file", {"goal": "read report.py", "path": self.p("shelf", "report.py")})], [self.fixes()[1]], "stop")
        self.assertIn("kv[0]", (self.play / "shelf" / "report.py").read_text(encoding="utf-8"))
        self.assertEqual([s["done"] for s in self.plan()][:2], [True, True])

    def test_a_reset_after_the_job_gets_no_check_step_after_it(self):
        from core.workplan import kinds, planner
        rows = [{"kind": "find", "what": "Run the tests"}, {"kind": "change", "what": "Fix the code"}, {"kind": "check", "what": "Run the tests again"},
                {"kind": "change", "what": "Reset the playground project to its original state"}]
        made = planner.tidy(rows, JOB + " Afterward, reset this project.", list(kinds.KINDS))
        self.assertEqual([k for k, _ in made], ["find", "change", "check", "change"])

    def test_tell_me_makes_no_file_step(self):
        self.steps = SHORT_PLAN + [("write", "Write a short report listing each bug and its fix")]
        self.say(JOB, "stop")
        self.assertNotIn("write", [s["kind"] for s in self.plan()])

    # ---------- round 2 ----------
    def test_an_edit_goes_to_the_change_step_it_is_about(self):
        self.steps = [("find", "Find the shelf code"), ("change", "Add lending functions to store.py"), ("change", "Add JSON save and load to the shelf"),
                      ("check", "Run the tests")]
        self.say("In the playground, add lending to the shelf and save the shelf to JSON, then run the tests so they pass.",
                 [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})],
                 [("step_done", {"answer": "Shelf in store.py keeps books in a dict."})],
                 [("write_file", {"goal": "JSON save and load for the shelf", "path": self.p("shelf", "saving.py"), "content": "import json\n"})], "stop")
        steps = self.plan()
        from core.workplan import store
        self.assertEqual([c["tool"] for c in store.calls(steps[2]["id"])], ["write_file"])

    def test_a_change_done_in_an_earlier_step_can_be_closed(self):
        self.steps = [("find", "Find the shelf code"), ("change", "Fix by_year"), ("change", "Fix the sort order too")]
        self.say(JOB, [("read_file", {"goal": "read report.py", "path": self.p("shelf", "report.py")})],
                 [("step_done", {"answer": "by_year sorts by count."})], self.fixes(), [self.run_cmd()],
                 [("step_done", {"answer": "The sort order was fixed together with by_year in step 2."})], "stop")
        steps = self.plan()
        self.assertTrue(steps[2]["done"])
        self.assertEqual(steps[2]["sure"], "medium")

    def test_an_empty_folder_is_a_finding_not_a_miss(self):
        self.steps = SHORT_PLAN
        (self.play / "docs").mkdir(exist_ok=True)
        self.say(JOB, [("list_folder", {"goal": "see the docs folder", "path": self.p("docs")})],
                 [("read_file", {"goal": "read store.py", "path": self.p("shelf", "store.py")})], "stop")
        self.assertIn("store.py: lines 1-25", self.tool_answers(2)[-1])

    def test_a_reason_alone_is_noted(self):
        self.steps = SHORT_PLAN
        self.say(JOB, [("search_files", {"goal": "find lending code", "text": "lend", "path": self.p()})],
                 [("change_plan", {"why": "there is no lending code yet; I will add it"})], "stop")
        said = self.tool_answers(2)[-1]
        self.assertIn("Noted: there is no lending code yet", said)
        self.assertIn("Go on with the NOW step", said)

    def test_an_ignored_replan_does_not_block_forever(self):
        self.steps = SHORT_PLAN
        read = lambda n: ("read_file", {"goal": f"read {n}", "path": self.p("shelf", n)})
        self.say(JOB, [("search_files", {"goal": "find lending code", "text": "lend", "path": self.p()})],
                 [read("store.py")], [read("books.py")], [read("report.py")], [read("__init__.py")], "stop")
        self.assertIn("NOT RUN", self.tool_answers(4)[-1])
        self.assertIn("__init__.py: lines", self.tool_answers(5)[-1])

    def test_a_check_dropped_after_a_passing_run_is_closed_with_it(self):
        self.steps = [("find", "Find the shelf code"), ("change", "Fix the four bugs"), ("change", "Fix the sort order"), ("check", "Run the tests and confirm")]
        self.say(JOB, [("read_file", {"goal": "read report.py", "path": self.p("shelf", "report.py")})],
                 [("step_done", {"answer": "by_year sorts by count."})], self.fixes(), [self.run_cmd()],
                 [("change_plan", {"why": "all done already", "drop": [3, 4]})], "stop")
        steps = self.plan()
        self.assertEqual([(s["done"], s["sure"]) for s in steps[2:]], [(True, "medium"), (True, "high")])
        self.assertIn("was not dropped", self.tool_answers(5)[-1])


if __name__ == "__main__":
    unittest.main()
