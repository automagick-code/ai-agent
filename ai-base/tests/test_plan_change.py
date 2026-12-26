"""A plan under way: what the planner sees of it, and its changes put in by number."""
import unittest

from core import plan_cards as pc
from core import plan_change as ch
from tasks import plan_cases as cases


class Change(unittest.TestCase):
    def test_all_numbers_mean_the_plan_before(self):
        plan = cases.at("2.1")
        java, ida = cases.card("get_ready", "Java 25", "it answers", what="java"), cases.card("choose", "another", "picked", who="he")
        new, wrong = ch.put_in(plan, {"wishes": ["free only"], "notes": [{"at": "3.1", "note": "use java 25"}, {"at": "7", "note": "x"}], "changes": [
            {"do": "add_before", "at": "2.1", "why": "java is missing", "cards": [java]}, {"do": "add_after", "at": "2.1", "why": "then", "cards": [ida]},
            {"do": "again", "at": "1.2", "why": "it costs money"}, {"do": "fill", "at": "4", "why": "its turn", "cards": [java]}, {"do": "new_goal", "at": "1", "goal": "between", "why": "x", "cards": [ida]}]})
        self.assertEqual(wrong, [])
        self.assertEqual(new["goals"][4]["know"], ["x"])              # goal 7 is not there: the last one keeps it
        self.assertIn("know: use java 25", ch.view(new))
        self.assertIn("Known already: java is missing", pc.words(new["goals"][2]["cards"][0]))
        self.assertEqual([g["goal"] for g in new["goals"]][1], "between")
        self.assertEqual([c["title"] for c in new["goals"][2]["cards"]], ["Java 25", "The decompiler he picked", "another"])
        self.assertIn("it costs money", new["goals"][0]["cards"][1]["tried"][0])
        self.assertNotIn("later", new["goals"][4])
        self.assertEqual(new["asked"][-1]["what"], "free only")
        self.assertEqual(plan, cases.at("2.1"))                       # the old one is untouched

    def test_done_work_is_never_thrown_away_and_wrong_numbers_are_said(self):
        plan = cases.at("3.1")
        new, wrong = ch.put_in(plan, {"changes": [{"do": "drop", "at": "1.1", "why": "x"}, {"do": "drop", "at": "9.1", "why": "x"}, {"do": "again", "at": "3", "why": "x"}]})
        self.assertEqual(new["goals"], plan["goals"])
        self.assertEqual(len(wrong), 2)
        self.assertIn("the plan has 1 to 4", wrong[0])

    def test_another_name_is_no_new_start(self):
        way = [cases.card("coding", "a script", "it runs")]
        plan = cases.tried(cases.at("2.1"), "one", "two")
        new, _ = ch.put_in(plan, {"changes": [{"do": "instead", "at": "2.1", "why": "another way", "cards": way}]})
        self.assertEqual(new["goals"][1]["cards"][1]["tried"], ["one", "two"])
        new["goals"][1]["cards"][1]["state"] = "not done"
        same, wrong = ch.put_in(new, {"changes": [{"do": "instead", "at": "2.2", "why": "x", "cards": way}]})
        self.assertIn("given up", wrong[0])
        self.assertEqual(len(ch.put_in(new, {"changes": [{"do": "instead", "at": "2.2", "why": "x", "cards": [cases.card("choose", "which", "picked", who="he")]}]})[0]["goals"][1]["cards"]), 3)

    def test_parts_keep_their_order(self):
        c = [cases.card("coding", "x", "y")]
        new, wrong = ch.put_in(cases.at("4"), {"changes": [{"do": "fill", "at": "4", "why": "w", "cards": c}, *({"do": "new_goal", "at": "4", "goal": g, "why": "w", "cards": c} for g in ("map", "sound", "whole"))]})
        self.assertEqual([g["goal"] for g in new["goals"]][4:], ["map", "sound", "whole"])
        self.assertEqual(wrong, [])

    def test_a_big_plan_is_short_where_it_is_done(self):
        text = ch.view(cases.CASES["deep_fine"][0])
        self.assertLess(len(text), 15000)
        self.assertIn("<== HERE", text)
        self.assertNotIn("\n   3.4 coding", text)
        self.assertIn("31. Save files, version 2", text)

    def test_the_cases_can_be_failed_and_passed(self):
        self.assertTrue(cases.CASES["fine"][2]["nothing changes"]({"changes": []}, None))
        for name, (plan, happened, tests) in cases.CASES.items():
            empty = {"means": "", "wishes": [], "changes": []}
            right = [bool(t(empty, ch.put_in(plan, empty)[0])) for t in tests.values()]
            self.assertEqual(all(right), "fine" in name or name in ("side_question", "small_turn"), name)


if __name__ == "__main__":
    unittest.main()
