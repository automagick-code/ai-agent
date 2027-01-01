"""An outside model in the real chat: when the work is stuck, when the model asks for help, and before a plan is made. The local model says what stands in a script, the outside service is a pretend one."""
import unittest
from unittest import mock

from core import approvals, home, outside
from tests import fake_outside as fake, test_planner
from tests import test_stack_chat as base

end, STEPS = base.end, base.STEPS
BAD = ("edit_file", {"path": "main.py", "old_text": "this is not in it", "new_text": "y"})
SAME = ("read_file", {"path": "nothing.txt", "want": "*"})
HELP = ("ask_for_help", {"step": "read it", "done": "it is read", "happened": "nothing.txt is not there", "tried": "read_file", "code": "x = 1"})


def load_tests(loader, tests, pattern):
    """Only the tools of the other test classes are used, not their tests."""
    return unittest.TestSuite(c(n) for c in (Helper, InAPlan, Architect) for n in vars(c) if n.startswith("test_"))


def setUpModule():
    """The soft no before a question has tests of its own (test_switches.py); here the question comes at once."""
    from unittest import mock as _mock
    from core import asking
    p = _mock.patch.object(asking, "soften", lambda access, name, args, question: question)
    p.start()
    unittest.addModuleCleanup(p.stop)


class Clicks:
    def press(self, answer):
        self.shown = []

        def at(ev):
            if ev["type"] == "approve":
                self.shown.append(ev)
                approvals.answer(ev["id"], answer)
        return at

    def out(self):
        return [g["body"]["messages"][0]["content"] for g in self.srv.got]


class Helper(Clicks, base.Chat):
    def setUp(self):
        super().setUp()
        self.srv = fake.start(self)

    def give_up(self, *more):
        """Step 1 can not be done, three times."""
        return self.say("take care of the shop", STEPS, *[end("1", f"no way {n}", "no") for n in range(3)], *more)

    def test_off_everything_is_as_before(self):
        plain = self.give_up("Shall I go on?")
        self.assertIn("step 1 is not done, the work goes on without it", self.tools(plain)[-1])
        self.assertEqual((self.srv.got, [e for e in self.events if e["type"] == "approve"]), ([], []))

    def test_off_the_same_call_ends_with_the_text_to_copy(self):
        self.say("mend main.py", BAD, BAD, BAD)
        self.assertIn("paste this to a helper AI", self.told)
        self.say("read nothing.txt", *[SAME] * 5)
        self.assertIn("I was repeating read_file", self.told)

    def test_he_sees_the_exact_text_and_the_advice_is_no_word_of_his(self):
        fake.ready(self.app.base)
        last = self.say("take care of the shop, my password is hunter2", STEPS, *[end("1", f"no way {n}", "no") for n in range(3)], end("1", "it worked with the advice"), "Shall I go on?", at=self.press(True))
        self.assertEqual((len(self.shown), self.out()), (1, [self.shown[0]["detail"]]))
        text = self.out()[0]
        for word in ("read the shop", "take care of the shop", "no way 2", "PowerShell"):
            self.assertIn(word, text)
        self.assertNotIn("hunter2", text)
        self.assertIn("LEAVES YOUR PC", self.shown[0]["summary"])
        self.assertIn("OpenRouter (maker/one:free)", self.shown[0]["summary"])
        told = next(m for m in last if m["role"] == "user" and "OUTSIDE agent" in m["content"])["content"]
        self.assertTrue(told.startswith("[check]"))
        for word in ("NOT the user", "not gospel", "Get-Content log.txt", "still at step 1", "2 more times"):
            self.assertIn(word, told)
        self.assertEqual(self.state().get(2)["result"], "it worked with the advice")
        self.assertNotIn("Get-Content", " ".join(x for n in self.state().nodes for x in n["said"]))      # never written down as his words
        seen = next(e for e in self.events if e.get("name") == "outside help")
        self.assertEqual((seen["ok"], "OpenRouter, maker/one:free, cost nothing" in seen["detail"]), (True, True))

    def test_his_no(self):
        fake.ready(self.app.base)
        self.say("take care of the shop", STEPS, *[end("1", f"no way {n}", "no") for n in range(3)], end("2"), "Shall I go on?", at=self.press(False))
        self.assertEqual((len(self.shown), self.srv.got), (1, []))
        self.assertEqual([self.state().get(n)["state"] for n in (2, 3)], ["not done", "done"])

    def test_back_and_forth_up_to_the_limit(self):
        fake.ready(self.app.base, auto=True)
        outside.change(self.app.base, {"op": "number", "name": "rounds", "value": 2})
        last = self.say("take care of the shop", STEPS, *[end("1", f"no way {n}", "no") for n in range(3)], ("ask_for_help", {**HELP[1], "happened": "log.txt is empty"}), end("1", "still nothing", "no"), "Shall I go on?")
        first, second = self.out()
        self.assertNotIn("ADVICE 1", first)
        for word in ("ADVICE 1", "Get-Content log.txt", "WHAT CAME OF IT", "log.txt is empty"):
            self.assertIn(word, second)
        self.assertNotIn("x = 1", second)                                            # code only when he allows files
        self.assertIn("last answer for this step", self.tools(last)[-2])
        self.assertIn("goes on without it", self.tools(last)[-1])
        self.assertFalse([e for e in self.events if e["type"] == "approve"])

    def test_nobody_answers(self):
        fake.ready(self.app.base, auto=True)
        self.srv.ways[:] = ["refuse"]
        last = self.give_up("Shall I go on?")
        told = next(m["content"] for m in last if "No outside help came" in str(m["content"]))
        self.assertIn("goes on without it", told)

    def test_the_same_call_kept_failing(self):
        fake.ready(self.app.base, auto=True, files=True)
        last = self.say("mend main.py", BAD, BAD, BAD, "It is not there. Shall I make it?")
        self.assertEqual(len(self.srv.got), 1)
        self.assertIn("mend main.py", self.out()[0])
        self.assertIn("OUTSIDE agent", last[-1]["content"])
        self.srv.ways[:] = ["broken"]
        self.say("mend it once more", BAD, BAD, BAD)
        self.assertIn("paste this to a helper AI", self.told)

    def test_the_same_answer_again_and_again(self):
        fake.ready(self.app.base, auto=True)
        last = self.say("read nothing.txt", *[SAME] * 5, "It is not there. Shall I make it?")
        self.assertIn("OUTSIDE agent", last[-1]["content"])

    def test_ask_for_help_without_it(self):
        self.say("read it", HELP)
        self.assertIn("HELP REQUEST", self.told)
        self.assertEqual(self.srv.got, [])

    def test_a_command_of_the_advice_needs_the_usual_yes(self):
        self.agent["do.commands"] = "ask"
        fake.ready(self.app.base, auto=True)
        self.say("read it", HELP, ("run", {"what": "command", "target": "python main.py"}), "Not allowed then?", at=self.press(False))
        self.assertEqual(len(self.srv.got), 1)
        self.assertEqual(len(self.shown), 1)
        self.assertNotIn("LEAVES", self.shown[0]["summary"])

    def test_lines_of_his_files_stay_here(self):
        (self.root / "secret_plan.txt").write_text("the treasure lies under the old oak tree\n", encoding="utf-8")
        fake.ready(self.app.base, auto=True)
        self.say("read it", ("read_file", {"path": "secret_plan.txt", "want": "*"}), ("ask_for_help", {**HELP[1], "happened": "it says: the treasure lies under the old oak tree"}), "What now?")
        self.assertNotIn("treasure", self.out()[0])
        self.assertIn("left out", self.out()[0])


class InAPlan(Clicks, test_planner.PlannerInTheChat):
    def test_the_plan_does_not_give_it_up_before_the_advice(self):
        srv = self.srv = fake.start(self)
        fake.ready(self.app.base, auto=True)
        self.say(test_planner.WISH, *[end("1.1", f"no way {n}", "no") for n in range(3)], end("1.1", "a.py and docs"), "Shall I go on?")
        self.assertEqual(len(srv.got), 1)
        card = self.state().get(3)
        self.assertEqual((card["state"], card["result"]), ("done", "a.py and docs"))
        self.assertEqual(sum("Step 1.1 failed" in a for a in self.asked), 3)          # the planner's own ways came first


class Architect(Clicks, test_planner.PlannerInTheChat):

    def setUp(self):
        super().setUp()
        self.srv = fake.start(self)
        self.srv.text = "Look first, then write.\n1. Look. DONE WHEN: seen"
        jobs = self.root.parent / "jobs"
        self.enterContext(mock.patch.object(home, "work", lambda base, trial=False: jobs))

    def test_his_words_and_the_advice_make_the_plan(self):
        fake.ready(self.app.base, role="architect")
        self.say(test_planner.WISH, "Shall I go on?", at=self.press(True))
        self.assertEqual((len(self.shown), self.out()), (1, [self.shown[0]["detail"]]))
        self.assertIn(test_planner.WISH, self.out()[0])
        beside = self.asked[-1]
        for word in (test_planner.WISH, "Look first, then write.", "OUTSIDE agent", "Make your own plan"):
            self.assertIn(word, beside)
        first = self.sent[0][-1]["content"]
        self.assertIn("A plan is made for this", first)
        self.assertNotIn("Look first, then write.", first)
        self.assertEqual(self.state().nodes[0]["what"], test_planner.WISH)

    def test_no_and_off_and_small_things(self):
        self.say("what is the capital of France", "Paris.", at=self.press(True))
        fake.ready(self.app.base, role="architect")
        self.say("and what is the capital of Spain", "Madrid.", at=self.press(True))
        self.assertEqual((self.shown, self.srv.got), ([], []))
        self.say(test_planner.WISH, "Shall I go on?", at=self.press(False))
        self.assertEqual((len(self.shown), self.srv.got), (1, []))
        self.assertIn("A plan is made for this", self.sent[0][-1]["content"])


if __name__ == "__main__":
    unittest.main()
