"""The stack (core/stack.py): the place, going up and down, checks, stuck, clearing."""
import json
import unittest

from core import stack
from core.stack import Stack
from core.record import size


def done(s, result="it is there", found="yes", step=None):
    return s.tool("step_finished", {"step": step or s.number(s.here), "looked_for": "x", "result": result, "found": found})


def call(n, name="run", big=0):
    return [{"role": "assistant", "content": "", "tool_calls": [{"id": f"c{n}", "type": "function", "function": {"name": name, "arguments": "{}"}}]}, {"role": "tool", "tool_call_id": f"c{n}", "content": "x" * big}]


class Place(unittest.TestCase):
    def job(self, *steps, **more):
        s = Stack(**more)
        s.say("take the program apart")
        if steps:
            s.tool("add_steps", {"steps": [{"what": x} for x in steps]})
        return s

    def test_down_and_up_again(self):
        s = self.job("find the kind", "code the functions", "try it")
        self.assertEqual(s.number(s.here), "1")
        self.assertIn("2 more steps", s.brief())
        self.assertIn("YOU ARE HERE", done(s, "it is native"))
        s.tool("add_steps", {"steps": [{"what": f"function {n}"} for n in range(1, 41)]})
        for _ in range(22):
            done(s)
        self.assertEqual(s.number(s.here), "2.23")
        s.tool("need_first", {"what": "the tests do not start"})
        s.tool("need_first", {"what": "a library is missing"})
        self.assertEqual(s.number(s.here), "2.23.1.1")
        got = done(s, "installed, version 2.1")
        self.assertTrue("back at step 2.23.1" in got and "installed, version 2.1" in got)
        got = done(s, "they start")
        self.assertIn("back at step 2.23: function 23", got)
        done(s)
        self.assertEqual(s.number(s.here), "2.24")

    def test_only_the_open_number(self):
        s = self.job("a thing", "b thing")
        self.assertIn("you are at step 1, not 2", done(s, step="2"))
        self.assertEqual(s.number(s.here), "1")

    def test_stopping_moves_nothing(self):
        s = self.job("a thing", "b thing")
        for _ in range(3):
            self.assertIn("step 1", s.stopped("Fixed!"))
        self.assertEqual(s.stopped("Fixed!"), "")
        self.assertEqual(s.number(s.here), "1")

    def test_an_ordinary_answer(self):
        s = Stack()
        s.say("what is the capital of france")
        self.assertEqual(s.stopped("Paris."), "")
        self.assertTrue(s.over)
        s.say("and of spain")
        self.assertEqual(len(s.kids(None)), 2)

    def test_he_says_something_in_between(self):
        s = self.job("a thing", "b thing")
        s.say("what is the capital of france")
        self.assertIn("The user has your answer", s.stopped("Paris."))
        self.assertEqual(s.number(s.here), "1")
        s.say("no, that is not right")
        self.assertIn("no, that is not right", s.block())
        done(s)
        self.assertNotIn("no, that is not right", s.block())

    def test_a_question_goes_to_him(self):
        s = self.job("a thing", "b thing")
        self.assertEqual(s.stopped("Which one do you want?"), "")

    def test_the_check_opens_a_job(self):
        fine = [False]
        s = self.job("a thing", "b thing", check=lambda node: (fine[0], "the tests", "Traceback\nKeyError: 'id'"))
        got = done(s)
        self.assertIn("KeyError: 'id'", got)
        self.assertEqual(s.number(s.here), "1.1")
        fine[0] = True
        done(s, "mended")
        self.assertEqual(s.number(s.here), "1")
        done(s)
        self.assertEqual(s.number(s.here), "2")

    def test_stuck_goes_on_and_comes_back_once(self):
        s = self.job("a", "a thing", "b thing", "c thing")
        for _ in range(3):
            got = done(s, "no way", "no")
        self.assertIn("goes on without it", got)
        self.assertEqual(s.number(s.here), "2")
        done(s)
        done(s)
        self.assertEqual(s.number(s.here), "1")       # once more at the end
        done(s, "no way", "no")
        self.assertEqual(s.number(s.here), "0")

    def test_three_in_a_row_stop_it(self):
        s = self.job("a thing", "b thing", "c thing", "d thing")
        for _ in range(9):
            got = done(s, "no way", "no")
        self.assertIn("the work stops here", got)
        self.assertTrue(s.over)

    def test_after_the_stop_his_word_goes_on_with_it(self):
        s = self.job("a thing", "b thing", "c thing", "d thing")
        for _ in range(9):
            done(s, "no way", "no")
        self.assertTrue(s.over)
        s.say("i installed it, go on")
        self.assertEqual((s.over, s.number(s.here), len(s.kids(None))), (False, "1", 1))
        self.assertIn("i installed it", s.block())

    def test_what_it_found_out_stays(self):
        s = self.job("a thing", "b thing", window=8000)
        s.speak("The price for kind H is missing in the table of 2025.")
        for n in range(80):
            s.note({"name": "read_file", "arguments": json.dumps({"path": f"file_{n}.py"})}, "x")
        self.assertIn("The price for kind H is missing", s.block())
        done(s)
        self.assertNotIn("The price for kind H is missing", s.did(s.here, 9000))

    def test_a_check_that_breaks(self):
        def broken(node):
            raise RuntimeError("x")
        s = self.job("a thing", "b thing", check=broken)
        done(s)
        self.assertEqual(s.number(s.here), "2")

    def test_clearing_keeps_the_place(self):
        s = self.job("a thing", "b thing", window=8000)
        done(s, "a is in a.txt")
        s.tool("need_first", {"what": "mend the tool"})
        chat, sent = [{"role": "system", "content": "sys"}, {"role": "user", "content": "take the program apart"}], None
        for n in range(60):
            chat += call(n, big=3000)
            s.note({"name": "run", "arguments": "{}"}, "x" * 3000)
            chat = s.fit(chat, 100)
            self.assertLessEqual(size(chat) + 100, 8000)
            ids = [c["id"] for m in chat for c in m.get("tool_calls", ())]
            self.assertEqual(ids, [m["tool_call_id"] for m in chat if m["role"] == "tool"])
        self.assertGreater(s.clears, 5)
        text = chat[1]["content"]
        for x in ("take the program apart", "a is in a.txt", "2 b thing", "step 2.1: mend the tool" if False else "mend the tool"):
            self.assertIn(x, text)
        self.assertEqual(sum("TOO BIG" in e["what"] for e in s.events), 1)

    def test_the_deepest_goes_first(self):
        s = self.job("a thing", "b thing")
        for n in range(6):
            s.tool("need_first", {"what": f"hole {n}"})
        for n in range(7):
            done(s, f"result {n} " + "y" * 200)
        full, short = "\n".join(s.lines(s.get(1), 9000)), "\n".join(s.lines(s.get(1), 900))
        self.assertIn("hole 5", full)
        self.assertNotIn("hole 5", short)
        self.assertIn("1 a thing", short)

    def test_kept_and_taken_up_again(self):
        s = self.job("a thing", "b thing")
        t = Stack()
        t.back(json.loads(json.dumps(s.state())))
        self.assertEqual(t.block(), s.block())

    def test_he_clicks(self):
        s = self.job("a thing", "b thing", "c thing")
        s.click(s.kids(s.get(1))[2]["id"])
        self.assertEqual(s.number(s.here), "3")
        done(s)
        self.assertEqual(s.number(s.here), "1")

    # ---------- found by tests/stack_fuzz.py ----------
    def test_a_click_loses_no_step(self):
        """He leaves a branch by a click: coming back goes to its open step, not to the job above it, which would close them all."""
        s = self.job("a thing", "b thing")
        s.tool("add_steps", {"steps": ["a one", "a two", "a three"]})
        done(s)
        s.click(s.kids(s.get(1))[1]["id"])
        self.assertEqual(s.number(s.here), "2")
        done(s)
        self.assertEqual(s.number(s.here), "1.2")
        s.click(1)                                    # a job with open steps: its first open one
        self.assertEqual(s.number(s.here), "1.2")

    def test_a_click_to_an_older_job_forgets_none(self):
        s = self.job("a thing", "b thing")
        done(s), done(s), done(s)
        s.say("another program")
        s.tool("add_steps", {"steps": ["c thing", "d thing"]})
        s.click(2)
        self.assertEqual(s.path()[0]["id"], 1)
        done(s)
        self.assertIn("Another one was left open", done(s))
        self.assertIn("c thing", s.brief())

    def test_a_click_after_the_stop(self):
        s = self.job("a thing", "b thing", "c thing", "d thing")
        for _ in range(9):
            done(s, "no way", "no")
        self.assertTrue(s.click(2))
        self.assertFalse(s.over)
        self.assertIn("another way", done(s, "no way", "no"))      # all its tries again
        done(s, "nobody needs it", "not needed")
        self.assertFalse(s.over)

    def test_what_is_closed_stays(self):
        s = self.job("a thing", "b thing")
        done(s, "a is in a.txt")
        self.assertFalse(s.drop(2))
        self.assertEqual(s.get(2)["result"], "a is in a.txt")

    def test_a_check_that_always_fails_comes_to_an_end(self):
        for changing in (False, True):
            n = [0]

            def check(node):
                n[0] += 1
                return False, "the tests", f"Error in part {n[0] * changing}"
            s = self.job("a thing", "b thing", check=check)
            for _ in range(1000):
                if s.over:
                    break
                done(s)
                self.assertLess(len(s.path()), 4)
            self.assertTrue(s.over)

    def test_the_number_has_to_be_right(self):
        s = self.job("a thing", "b thing")
        for step in ("Step 2: b thing", "#2", "", None):
            self.assertIn("you are at step 1", s.tool("step_finished", {"step": step, "result": "there"}))
        self.assertIn("step 1 is finished", s.tool("step_finished", {"step": "Step 1: a thing", "result": 7}))
        done(s)
        self.assertIn("you are at step 0", done(s, step="1"))      # the same call twice in one turn does not close the whole job
        self.assertIn("finished", s.tool("step_finished", {"step": 0, "result": "all"}))

    def test_no_is_no(self):
        for no in ("No", False, "not_found"):
            s = self.job("a thing", "b thing")
            self.assertIn("Choose one", done(s, "no way", no))

    def test_the_same_list_again_does_not_go_down(self):
        s = self.job("a thing", "b thing")
        self.assertIn("there already", s.tool("add_steps", {"steps": ["a thing", "b thing"]}))
        self.assertIn("too many", s.tool("add_steps", {"steps": [f"part {n}" for n in range(201)]}))
        self.assertEqual(len(s.nodes), 3)
        for n in range(40):
            s.tool("need_first", {"what": f"hole {n}"})
        self.assertLessEqual(len(s.path()), 21)

    def test_giant_things_fit(self):
        s = self.job("a thing " * 900, "b thing", window=6000)
        for n in range(12):
            s.tool("need_first", {"what": f"hole {n} " + "deep " * 300})
            s.say("and mind this " * 100)
        chat = [{"role": "system", "content": "sys"}, *call(1, big=90000)]
        chat[1]["reasoning_content"] = "t" * 50000
        chat[1]["tool_calls"][0]["function"]["arguments"] = json.dumps({"path": "a.py", "content": "\\\n" * 50000})
        got = s.fit(chat, 500)
        self.assertLess(size(got) + 500, 6000 * .8)
        self.assertEqual(json.loads(got[2]["tool_calls"][0]["function"]["arguments"])["path"], "a.py")
        self.assertIn(f"step {s.number(s.here)}", got[1]["content"])

    def test_the_news_name_the_place_of_now(self):
        s = self.job("a thing", "b thing", "c thing")
        s.click(3)
        done(s)
        self.assertIn("step 3", s.fit([])[-1]["content"])

    def test_the_block_after_the_end(self):
        s = self.job("a thing", "b thing")
        done(s), done(s), done(s)
        self.assertIn("No step is open", s.block())
        self.assertNotIn("YOU ARE HERE", s.block())

    def test_a_reminder_is_not_taken_for_the_old_place(self):
        s = self.job(window=6000)
        s.here["clears"] = 1
        told = s.stopped("Fixed!")
        got = s.fit([{"role": "system", "content": "sys"}, *call(1, big=20000), {"role": "user", "content": told}])
        self.assertEqual(got[-1]["content"], told)

    def test_look_again_in_the_job_of_now(self):
        s = self.job("old thing", "b thing")
        done(s), done(s), done(s)
        s.say("another program")
        s.tool("add_steps", {"steps": ["new thing", "d thing"]})
        self.assertIn("new thing", s.tool("look_again", {"step": "1"}))

    def test_a_question_in_the_middle_does_not_end_the_work(self):
        s = self.job()
        s.note({"name": "run", "arguments": "{}"}, "ok")
        s.say("what is the capital of france")
        got = s.stopped("Paris.")
        self.assertIn("Now go on with: \"take the program apart\"", got)
        self.assertFalse(s.over)
        self.assertIn("still to do", s.stopped("No, none of it is there yet."))      # that closed the whole job on 12-25
        self.assertEqual(s.stopped("All of it is there."), "")
        self.assertTrue(s.over)

    def test_own_instructions(self):
        s = self.job(how=lambda node: "Open ten pages." if "research" in node["what"] else "")
        self.assertNotIn("ten pages", s.block() + s.brief())
        s.tool("add_steps", {"steps": ["research it", "b thing"]})
        self.assertIn("Open ten pages.", s.brief())
        self.assertEqual(s.block().count("Open ten pages."), 1)
        done(s)
        self.assertNotIn("ten pages", s.block())

    def test_every_alphabet(self):
        s = self.job("первый шаг", "второй шаг")
        self.assertIn("2 steps", s.tool("add_steps", {"steps": ["третий шаг", "четвёртый шаг"]}))

    def test_a_wish_said_in_the_middle_goes_up(self):
        s = self.job("a thing", "b thing")
        s.say("and it should say how many it are")
        done(s)
        done(s)
        self.assertEqual(s.number(s.here), "0")
        self.assertIn("how many it are", s.brief())

    def test_forty_looks_without_a_change(self):
        s = self.job("look at it", "write it")
        said = []
        for n in range(41):
            s.note({"name": "run", "arguments": {"target": f"old.exe {n}"}}, "WORKED")
            said.append(s.tag("run"))
        self.assertIn("40 calls in a row", said[39])
        self.assertIn("You are at step 1", said[40])
        s.note({"name": "write_file", "arguments": {"path": "a.txt"}}, "ok")
        self.assertEqual(s.here["quiet"], 0)

    def test_300_random_workers(self):
        from tests import stack_fuzz
        for seed in range(300):
            got = stack_fuzz.one(seed, 9)
            self.assertIsNone(got, got and got[:3])


if __name__ == "__main__":
    unittest.main()
