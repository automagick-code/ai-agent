"""One report for several steps (core/stack_also.py), and what a step is told was done before it began (core/step_before.py)."""
import json
import unittest

from core import stack, stack_also, stack_view, step_before
from core.stack import DONE, OPEN, WAITING, Stack
from tests import test_plan_walk, test_stack_chat


def also(*pairs):
    return [{"step": a, "result": b} for a, b in pairs]


class Several(unittest.TestCase):
    def job(self, *steps, said="make the program", **more):
        s = Stack(**more)
        s.say(said)
        s.tool("add_steps", {"steps": [{"what": x} for x in steps]})
        return s

    def done(self, s, *pairs, result="written and tried", **more):
        return s.tool("step_finished", {"step": s.number(s.here), "result": result, "also": also(*pairs), **more})

    def states(self, s):
        return "".join({DONE: "D", WAITING: "w", OPEN: "o"}.get(n["state"], "x") for n in s.kids(s.get(1)))

    def test_the_named_ones_are_closed_and_the_next_open_one_comes(self):
        s = self.job("write the reader", "write the tests", "write the readme", "try it all")
        said = self.done(s, ("2", "six tests in test_reader.py"), ("3", "README has the commands"))
        self.assertIn("Closed with it: 2, 3.", said)
        self.assertEqual((self.states(s), s.number(s.here)), ("DDDo", "4"))
        rows = stack_view.view(s, 100)["items"]       # the page shows them as done, with what was done
        self.assertEqual([r["stands"] for r in rows], ["done", "done", "done", "open"])
        self.assertEqual(rows[1]["result"], "six tests in test_reader.py")

    def test_the_last_ones_together_end_the_steps(self):
        s = self.job("write the reader", "write the tests")
        self.assertIn("step 0", self.done(s, ("2", "six tests, all pass")))
        self.assertEqual(self.states(s), "DD")

    def test_a_small_job_without_steps_is_told_when_it_goes_in_circles(self):
        s = Stack()
        s.say("who used it at night?")
        said = [s.tag("run") for _ in range(20)]
        self.assertEqual([bool(x) for x in said], ([False] * 9 + [True]) * 2)
        self.assertIn("that is the answer", said[9])
        self.assertEqual(s.tag("read_file"), "")
        s = self.job("write the reader", "write the tests")      # a job with steps has its own words for it
        self.assertNotIn("small job", "".join(s.tag("run") for _ in range(20)))

    def test_a_small_job_that_only_looks_is_told_too(self):
        s, said = Stack(), []
        s.say("one of them used it at night, who?")
        for n in range(15):
            s.note({"name": "read_file", "arguments": "{}"}, "ann, bob, cy, dee")
            said.append("looks in this" in s.tag("read_file"))
        self.assertEqual([n + 1 for n, x in enumerate(said) if x], [8, 14])
        s.note({"name": "write_file", "arguments": "{}"}, "written")
        self.assertEqual(s.tag("write_file"), "")

    def test_only_a_real_open_step_of_this_job(self):
        s = self.job("write the reader", "write the tests", "write the readme")
        self.done(s)
        said = self.done(s, ("1", "written again now"), ("0", "all of it made"), ("7", "made that one too"), ("3.1", "made that one too"), ("3", "README written, short"))
        self.assertIn("1 (it is closed already", said)
        self.assertIn("0 (you come back to it", said)
        self.assertIn("7 (there is no such step)", said)
        self.assertIn("Closed with it: 3.", said)

    def test_a_number_alone_is_not_enough(self):
        for text in ("", "done", "It is already done.", "yes"):
            s = self.job("write the reader", "write the tests")
            self.assertIn("say in a few words", self.done(s, ("2", text)), text)
            self.assertEqual(self.states(s), "Do")

    def test_a_step_that_asks_or_waits_stays(self):
        for what in ("Ask him which colour he wants", "Let the user choose the format", "Wait for the big download", "Show it and get his yes"):
            s = self.job("write the reader", what, "write the readme")
            self.assertIn("asks the user something or waits", self.done(s, ("2", "took blue, as usual")), what)
            self.assertEqual(self.states(s), "Dow")
        s = self.job("write the reader", "write the tests")
        s.kids(s.get(1))[1]["hold"] = True            # he switched it to red
        self.assertIn("waits for the user", self.done(s, ("2", "six tests, all pass")))
        s = self.job("write the reader", "write the tests")
        self.assertIn("still waits", self.done(s, ("2", "written, waiting for your answer")))

    def test_his_wish_is_not_swallowed(self):
        s = self.job("write the reader", "write the page", "write the readme")
        s.click(3)
        s.say("the headline has to be green")
        s.click(2)
        said = self.done(s, ("2", "page.html written with a table"), ("3", "README has the commands"))
        self.assertIn("what became of: \"the headline has to be green\"", said)
        self.assertEqual((s.number(s.here), self.states(s)), ("2", "DoD"))
        s = self.job("write the reader", "write the page", "write the readme")
        s.click(3)
        s.say("the headline has to be green")
        s.click(2)
        self.assertIn("Closed with it: 2.", self.done(s, ("2", "page.html written, its headline is green")))
        self.assertIn("headline has to be green", " ".join(s.get(1)["heard"]))      # and it still stands there at the end

    def test_a_line_of_his_list_counts_as_a_wish(self):
        s = self.job("sort the guests by town", "give the smallest boat of the harbour", said="do these:\n1. sort the guests by town, the empty towns last\n2. give the name of the smallest boat of the harbour, in capitals")
        self.assertTrue(s.get(3)["source"])
        self.assertIn("what became of", self.done(s, ("2", "function made and tried")))
        self.assertEqual(self.states(s), "Do")

    def test_a_parent_does_not_swallow_its_open_children(self):
        def deep():
            s = self.job("write the reader", "write the tests", "write the readme")
            s.click(3)
            s.tool("add_steps", {"steps": [{"what": "tests of the reader"}, {"what": "tests of the writer"}]})
            s.click(2)
            return s
        s = deep()
        said = self.done(s, ("2", "all tests are written"))
        self.assertIn("2 (it holds open steps: 2.1, 2.2)", said)
        self.assertEqual(s.number(s.here), "2.1")
        s = deep()
        said = self.done(s, ("2", "all tests are written"), ("2.1", "four tests, all pass"), ("2.2", "two tests, all pass"))
        self.assertIn("Closed with it: 2, 2.1, 2.2.", said)
        self.assertEqual(s.number(s.here), "3")

    def test_a_file_that_is_not_there_is_seen_by_the_app(self):
        look = lambda n: (False, "the file", "README.md is not there") if "readme" in n["what"] else None      # noqa: E731
        s = self.job("write the reader", "write the readme", check=look)
        self.assertIn("2 (README.md is not there)", self.done(s, ("2", "README has the commands")))
        self.assertEqual(self.states(s), "Do")

    def test_nothing_is_closed_when_the_step_itself_is_not(self):
        s = self.job("write the reader", "write the tests")
        for more in ({"step": "2"}, {"found": "no"}):
            self.assertIn("stay open too", self.done(s, ("2", "six tests, all pass"), **more))
            self.assertEqual(self.states(s), "ow")

    def test_however_the_model_writes_it(self):
        want = [("1.4", "wrote the tests"), ("1.5", "README too")]
        for rows in (also(*want), dict(want), ["1.4: wrote the tests", "step 1.5 - README too"], "1.4: wrote the tests; 1.5: README too", [{"step": "Step 1.4", "done": "wrote the tests"}, {"step": 1.5, "result": "README too"}]):
            self.assertEqual(stack_also.read(rows), want, rows)
        for rows in (None, 7.5, True, [], {}, [[]], [None], "", {"step": None}, [{"step": [], "result": {}}]):
            stack_also.read(rows)


class Planned(test_plan_walk.Walk):
    """The same with a plan (the tests of the plan itself run in their own file)."""

    def test_the_planner_hears_of_all_of_them_at_once(self):
        s = self.start()
        self.done("1.1", "A and B")
        s.stopped("A or B?")
        s.say("take B")
        n = len(self.heard)
        said = self.done("1.2", "B, he says", also=also(("2.1", "converted all 7 files with B"), ("3", "the rest is made too")))
        self.assertIn("Closed with it: 2.1.", said)
        self.assertIn("3 (it gets its own steps", said)
        self.assertIn("Done along with it: step 2.1. Result: converted all 7 files with B", self.heard[n])
        self.assertEqual(len([h for h in self.heard[n:] if "is finished" in h]), 1)      # one question to the model, not two

    def test_his_choice_is_not_closed_along(self):
        s = self.start()
        self.assertIn("1.2 (it asks the user", self.done("1.1", "A and B", also=also(("1.2", "took B, it is faster"))))
        self.assertEqual(s.number(s.here), "1.2")


for name in [n for n in dir(test_plan_walk.Walk) if n.startswith("test_")]:
    setattr(Planned, name, None)


class Before(unittest.TestCase):
    def job(self, *steps):
        s = Stack()
        s.say("make the program")
        s.tool("add_steps", {"steps": [{"what": x} for x in steps]})
        return s

    def do(self, s, name, got="ok", **args):
        s.note({"name": name, "arguments": json.dumps(args)}, got, "C:\\w")

    def test_it_is_told_what_touches_the_step(self):
        s = self.job("write shop.py", "write the tests for the shop", "update README.md", "draw the logo")
        self.assertNotIn("may touch it", s.brief())
        self.do(s, "write_file", path="C:\\w\\p\\shop.py", content="x")
        self.do(s, "write_file", path="p\\tests\\test_shop.py", content="x")
        self.do(s, "run_command", "Ran 6 tests: OK\n[Files in C:\\w: created 0, changed 0, deleted 0.]", command="python -m unittest")
        self.do(s, "edit_file", path="p/README.md", old_text="a", new_text="b")
        self.assertNotIn("may touch it", s.brief())   # its own work is no news
        said = s.tool("step_finished", {"step": "1", "result": "made"})
        self.assertIn("- p/tests/test_shop.py: written (step 1, call 2)", said)
        self.assertIn("- tests: Ran 6 tests: OK (step 1, call 3, files were changed after that)", said)
        self.assertIn("step_finished at once", said)
        self.assertNotIn("README", said)
        self.assertLess(said.count("\n", said.index("Done in this job")), 6)
        said = s.tool("step_finished", {"step": "2", "result": "made"})
        self.assertIn("- p/README.md: changed (step 1, call 4)", said)
        self.assertNotIn("test_shop", said)
        self.assertNotIn("may touch it", s.tool("step_finished", {"step": "3", "result": "made"}))

    def test_files_of_commands_failures_and_throwaway_files(self):
        s = self.job("look", "convert the songs to mp3", "x")
        self.do(s, "run_command", "[Files in C:\\w: created 3 (out/a.mp3, out/b.mp3, out/c.mp3), changed 0, deleted 1 (old.mp3).]", command="x")
        self.do(s, "write_file", "error: no", path="songs.txt")
        self.do(s, "write_file", path="_songs.py")
        said = s.tool("step_finished", {"step": "1", "result": "made"})
        self.assertIn("out/c.mp3 and 2 more beside it: made by a command", said)
        self.assertEqual(said.count("\n- "), 1)

    def test_another_job_does_not_count_and_a_restart_forgets_nothing(self):
        s = self.job("write shop.py", "test shop.py")
        self.do(s, "write_file", path="shop.py")
        s.tool("step_finished", {"step": "1", "result": "made"})
        t = Stack()
        t.back(json.loads(json.dumps(s.state())))
        self.assertIn("shop.py: written", t.brief())
        self.assertEqual(t.brief(), s.brief())
        old = {k: v for k, v in s.state().items() if k != "made"}
        t = Stack()
        t.back(old)                                   # kept by an older version of the app
        self.assertNotIn("may touch it", t.brief())
        s.tool("step_finished", {"step": "2", "result": "made"})
        s.tool("step_finished", {"step": "0", "result": "made"})
        s.say("now a new one")
        s.tool("add_steps", {"steps": [{"what": "mend shop.py"}, {"what": "y y"}]})
        self.assertNotIn("may touch it", s.brief())

    def test_the_tool_says_so_and_nobody_has_to_prove_anything(self):
        about = json.dumps(stack.specs()[0])
        self.assertIn("\"also\"", about)
        self.assertNotIn("also", stack.specs()[0]["function"]["parameters"]["required"])
        self.assertNotRegex(json.dumps(stack.specs()) + stack.RULES + step_before.told.__doc__, r"(?i)\bprove\b")


class InTheChat(test_stack_chat.Chat):
    """Through the page's address, the loop and a model that speaks by a script."""

    def test_one_report_in_the_real_chat(self):
        write = ("write_file", {"path": "report.md", "content": "# Report\n"})
        last = self.say("do all of it", test_stack_chat.STEPS, write, test_stack_chat.end("1"),
                        ("step_finished", {"step": "2", "result": "looked", "also": also(("3", "report.md has the numbers"))}), test_stack_chat.end("0"), "Finished.")
        texts = [m["content"] for m in last if m["role"] == "tool"]
        self.assertNotIn("may touch it", texts[2])    # "run the tests": the report has nothing to do with it
        self.assertIn("Closed with it: 3.", texts[3])
        self.assertEqual([i["stands"] for i in self.plan()["items"]], ["done"] * 3)
        for a, b in zip(self.sent, self.sent[1:]):    # what was sent does not change
            self.assertEqual(b[:len(a)], a)

    def test_a_step_done_ahead_is_shown_when_it_opens(self):
        write = ("write_file", {"path": "report.md", "content": "# Report\n"})
        last = self.say("do all of it", test_stack_chat.STEPS, write, test_stack_chat.end("1"), test_stack_chat.end("2"), test_stack_chat.end("3"), test_stack_chat.end("0"), "Finished.")
        self.assertIn("- report.md: written (step 1, call 2)", [m["content"] for m in last if m["role"] == "tool"][3])


for name in [n for n in dir(test_stack_chat.Chat) if n.startswith("test_")]:
    setattr(InTheChat, name, None)


if __name__ == "__main__":
    unittest.main()
