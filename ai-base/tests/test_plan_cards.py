"""The plan on paper: what an answer may look like, and what the app sends back."""
import unittest

from core import plan_cards as pc
from core import stack_kinds
from core.stack import Stack


class PlanCards(unittest.TestCase):
    plan = {"project": "tv", "asked": ["stop the ads", "a long explanation"], "rules": ["no new box"],
            "goals": [{"goal": "known", "covers": [1], "cards": [{"card": "look", "title": "look", "blanks": {"what": "tv"}, "done_when": "a list", "wait": False}]}], "note": ""}

    def test_what_has_no_goal_is_sent_back_by_name(self):
        self.assertIn('2. "a long explanation"', pc.wrong(self.plan))
        whole = dict(self.plan, goals=self.plan["goals"] + [{"goal": "written", "covers": [2], "later": "until it is known"}])
        self.assertEqual(pc.wrong(whole), "")
        self.assertIn("waits for: until it is known", pc.shown(whole))
        self.assertIn("RULE: no new box", pc.shown(whole))

    def test_finding_out_is_not_doing(self):
        one = {"asked": [{"what": "make a new program", "gives": "something made or changed"}], "goals": [{"goal": "known", "covers": [1], "cards": [{"card": "look"}]}]}
        self.assertIn("none that brings something made or changed", pc.wrong(one))
        one["goals"].append({"goal": "made", "covers": [1], "later": "until it is known"})
        self.assertEqual(pc.wrong(one), "")

    def test_a_plain_question_needs_no_goal(self):
        self.assertEqual(pc.wrong({"asked": [{"what": "capital of peru", "gives": "an answer"}], "goals": []}), "")

    def test_every_card_has_its_own_blanks_and_a_goal_has_cards_or_waits(self):
        goals = pc.shape()["properties"]["goals"]["items"]["anyOf"]
        self.assertEqual([("cards" in g["required"], "later" in g["required"]) for g in goals], [(True, False), (False, True)])
        for card in goals[0]["properties"]["cards"]["items"]["anyOf"]:
            self.assertEqual(card["properties"]["blanks"]["required"], list(pc.CARDS[card["properties"]["card"]["const"]]["blanks"]))
        for name in pc.CARDS:
            self.assertIn(f"- {name}: ", pc.system())

    def test_the_app_walks_a_plan_and_he_picks_himself(self):
        card = lambda n, **b: {"card": n, "title": f"title {n}", "blanks": b, "done_when": f"end {n}"}      # noqa: E731
        plan = {"rules": ["leave D: alone"], "goals": [
            {"goal": "know", "cards": [card("research", question="which"), card("choose", what="way", counts="free", who="he")]},
            {"goal": "one", "cards": [card("run", what="convert")]}, {"goal": "all", "later": "until one works"}]}
        s = Stack(how=lambda n: pc.how(n, stack_kinds.how))
        s.say("research how to do it, then do it")
        pc.onto(s, plan)
        self.assertEqual(s.number(s.here), "1.1")
        self.assertIn("leave D: alone", pc.start(s))
        self.assertIn("notes", s.brief())                                    # the research way of the app
        s.tool("step_finished", {"step": "1.1", "result": "A and B"})
        self.assertIn("ask him which one", s.brief())
        self.assertIn("the user picks here", s.tool("step_finished", {"step": "1.2", "result": "A"}))
        self.assertEqual(s.stopped("A or B. I would take A."), "")            # back to him, no pushing on
        s.say("take B")
        self.assertIn("step 1", s.tool("step_finished", {"step": "1.2", "result": "B, he says"}))
        s.tool("step_finished", {"step": "1", "result": "B"})
        self.assertIn("try it on ONE", s.brief())
        self.assertNotIn("notes file", s.brief())                            # "research" in his whole wish is no way for every step
        self.assertIn("left open until now (until one works)", s.tool("step_finished", {"step": "2", "result": "one done"}))
        s.tool("step_finished", {"step": "3", "result": "all"})
        s.tool("step_finished", {"step": "0", "result": "all"})
        self.assertTrue(s.over)


if __name__ == "__main__":
    unittest.main()
