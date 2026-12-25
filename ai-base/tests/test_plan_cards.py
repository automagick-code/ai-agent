"""The plan on paper: what an answer may look like, and what the app sends back."""
import unittest

from core import plan_cards as pc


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


if __name__ == "__main__":
    unittest.main()
