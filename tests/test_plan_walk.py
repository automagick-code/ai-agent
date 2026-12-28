"""The planner in the place-keeper: it is asked at five moments, its changes are put into the tree, and the worker goes on at the right place."""
import unittest

from core import plan_cards as pc
from core import plan_walk, stack_kinds
from core.stack import DONE, MISSED, SKIPPED, Stack


def card(n, title=None, **b):
    return {"card": n, "title": title or f"title {n}", "blanks": b, "done_when": f"end {n}"}


def change(*changes, notes=(), means="so it is"):
    return {"means": means, "wishes": [], "notes": list(notes), "changes": [{"why": "because", **c} for c in changes]}


class Walk(unittest.TestCase):
    def start(self, *answers, check=None):
        self.heard, self.answers = [], dict(answers)
        plan = {"project": "p", "asked": [], "rules": ["leave D: alone"], "goals": [
            {"goal": "know", "covers": [], "cards": [card("research", question="which"), card("choose", what="way", counts="free", who="he")]},
            {"goal": "one", "covers": [], "cards": [card("run", what="convert")]}, {"goal": "all", "covers": [], "later": "until one works"}]}

        def ask(system, text, shape):
            happened = text.split("WHAT HAPPENED\n")[1]
            self.heard.append(happened)
            got = next((v for k, v in self.answers.items() if k in happened), change())
            if isinstance(got, Exception):
                raise got
            return got
        s = self.s = Stack(how=lambda n: pc.how(n, stack_kinds.how), check=check)
        s.say("research how to do it, then do it")
        self.w = plan_walk.Walk(s, plan, ask)
        return s

    def done(self, step, result="ok", **more):
        return self.s.tool("step_finished", {"step": step, "result": result, **more})

    def test_from_the_beginning_to_the_end(self):
        s = self.start(("turn of goal 3", change({"do": "fill", "at": "3", "cards": [card("use", workflow="w", on="x")]})))
        self.assertIn("leave D: alone", pc.start(s))
        self.assertIn("step 1.1", s.brief())
        self.assertIn("notes", s.brief())                             # the app's way of doing research
        self.assertIn("ask him which one", self.done("1.1", "A and B"))
        self.assertIn("the user picks here", self.done("1.2", "A"))
        self.assertEqual(s.stopped("A or B. I would take A."), "")    # back to him, no pushing on
        s.say("take B")
        said = self.done("1.2", "B, he says")
        self.assertIn("step 2.1", said)                               # goal 1 was closed by the app
        self.assertIn("try it on ONE", said)
        self.assertNotIn("notes file", said)                          # "research" in his whole wish is no way for every step
        self.assertIn("step 3.1", self.done("2.1"))
        self.assertIn("step 0", self.done("3.1"))
        self.assertTrue(any("Every step of the plan is done" in h for h in self.heard))
        self.done("0", "all")
        self.assertTrue(s.over)

    def test_you_decide_is_said_once(self):
        s = self.start(("turn of goal 3", change({"do": "fill", "at": "3", "cards": [card("use", workflow="w", on="x")]})))
        pc.start(s)
        s.say("You decide. Take the simplest way.")
        self.done("1.1", "A and B")
        said = self.done("1.2", "A, he left it to me")
        self.assertNotIn("the user picks here", said)
        self.assertIn("step 2.1", said)

    def test_what_is_missing_comes_first_and_then_the_step_again(self):
        s = self.start(("no java", change({"do": "add_before", "at": "1.1", "cards": [card("get_ready", "Java", what="java")]}, notes=[{"at": "2.1", "note": "java is in C:\\j"}])))
        said = self.done("1.1", "no java here", found="no")
        self.assertIn("Java", said)
        self.assertIn("step 1.1", said)
        self.assertIn("step 1.2", self.done("1.1", "java is there"))
        self.assertIn("title research", s.here["what"])
        self.done("1.2")
        s.say("hm")
        self.done("1.3")
        self.assertIn("java is in C:\\j", s.brief())

    def test_the_same_thing_is_given_up_after_four_ways(self):
        s = self.start(("does not go", change({"do": "instead", "at": "1.1", "cards": [card("run", "again another way")]})))
        self.answers = {"does not go": None}
        for n in range(1, 5):
            self.answers["does not go"] = change({"do": "instead", "at": f"1.{n}", "cards": [card("run", f"way {n}")]})
            said = self.done(f"1.{n}", "does not go", found="no")
        self.assertIn("The app gives it up", self.heard[-1])
        self.assertEqual(s.here["what"].split(".")[0], "title choose")
        self.assertIn("step 1.", said)
        states = [k["state"] for k in s.kids(s.kids(s.get(1))[0])]
        self.assertEqual(states[:4], [SKIPPED] * 3 + [MISSED])

    def test_a_giant_is_cut_when_it_begins(self):
        s = self.start(("Step 2.1 is about to begin", change({"do": "instead", "at": "2.1", "cards": [card("run", "part one")]}, {"do": "new_goal", "at": "2", "goal": "part two", "cards": [card("run", "part two")]})))
        self.done("1.1")
        s.say("B")
        self.assertIn("part one", self.done("1.2"))
        self.assertEqual(sum("about to begin" in h for h in self.heard), 1)      # the giant; its parts are not cut once more (12-27)
        self.assertIn("part two", self.done(s.number(s.here)))

    def test_his_wish_in_the_middle_and_a_planner_that_is_silent(self):
        s = self.start(("also mp4", change({"do": "add_after", "at": "2.1", "cards": [card("run", "mp4 too")]})), ("Step 1.1 is finished", OSError("away")))
        s.say("also mp4 please")
        self.assertEqual(s.number(s.here), "1.1")                     # it stays where it is
        self.assertIn("also mp4", s.brief())
        self.assertIn("step 1.2", self.done("1.1"))                   # no answer: on as planned
        s.say("B")
        self.done("1.2")
        self.assertIn("mp4 too", self.done("2.1"))

    def test_the_last_look_finds_something_and_a_finished_step_is_done_again(self):
        s = self.start(("turn of goal 3", change({"do": "drop", "at": "3"})), ("Every step", change({"do": "again", "at": "2.1"})))
        self.done("1.1")
        s.say("B")
        self.done("1.2")
        self.assertIn("step 2.1", self.done("2.1", "half"))
        self.assertIn("because", s.kids(s.get(1))[1] and self.w.plan["goals"][1]["cards"][0]["tried"][0])
        self.assertIn("step 0", self.done("2.1", "whole"))
        self.assertEqual(s.kids(s.get(1))[1]["state"], DONE)


if __name__ == "__main__":
    unittest.main()
