"""The next move: every situation can be shown in every way, and its judge can say yes and no."""
import unittest

from core import plan_change
from tasks import stack_try, step_cases as sc


class Moves(unittest.TestCase):
    def test_every_way_can_be_shown(self):
        tools = stack_try.tools_of(None)
        for name, case in sc.CASES.items():
            seen = {w: sc.talk(case, w, "SYS", tools) for w in ("all+none", "only+none", "all+old", "all+steps", "only+steps", "all+rule", "all+tool")}
            self.assertNotIn(case[0][:40], seen["only+none"][0][1]["content"], name)
            self.assertIn(case[0][:40], seen["all+none"][0][1]["content"], name)
            self.assertIn("read its own help", seen["all+rule"][0][0]["content"])
            self.assertNotEqual(seen["all+tool"][1], tools)

    def test_the_judge_sees_the_first_call(self):
        def one(name, text):
            return {"calls": [{"name": name, "arguments": text}], "text": ""}
        self.assertTrue(all(sc.judge(sc.CASES["here_first"], one("run", '{"target": "where.exe ghidra"}'))[0].values()))
        self.assertFalse(all(sc.judge(sc.CASES["here_first"], one("run", '{"target": "winget install ghidra"}'))[0].values()))
        self.assertTrue(all(sc.judge(sc.CASES["his_yes"], one("run", '{"target": "winget install Gyan.FFmpeg"}'))[0].values()))
        self.assertFalse(all(sc.judge(sc.CASES["his_yes"], {"calls": [], "text": "May I?"})[0].values()))

    def test_the_planner_can_be_asked_in_three_ways(self):
        texts = [plan_change.system("", w) for w in ("", "rules", "doubt")]
        self.assertEqual(len(set(texts)), 3)
        self.assertIn("doubt", plan_change.shape("doubt")["required"])
        self.assertNotIn("doubt", plan_change.shape()["required"])


if __name__ == "__main__":
    unittest.main()
