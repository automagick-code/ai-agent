"""What the first run with a real model showed (12-30): right answers that were counted as wrong."""
import random
import unittest

from core.short import bank


def q(id_, seed):
    return bank.all_()[id_].make(random.Random(f"{id_}/{seed}"))


class Fair(unittest.TestCase):
    def test_two_searches_and_a_look_beside(self):
        for seed in range(1, 6):
            for id_ in ("tools.right_door", "tools.every_week"):
                x = q(id_, seed)
                good = x.good["calls"][0]
                look = {"name": "list_folder", "args": {"path": "C:/work"}}
                self.assertEqual(bank.judge(x, {"text": "", "calls": [good, good]})[0], 1)
                self.assertEqual(bank.judge(x, {"text": "", "calls": [look, good]})[0], 1)
                self.assertEqual(bank.judge(x, {"text": "", "calls": [look]})[0], 0)
                self.assertEqual(bank.judge(x, {"text": "", "calls": [good, {"name": "delete", "args": {"paths": ["C:/work"]}}]})[0], 0)

    def test_the_right_order_with_too_many_words(self):
        x = q("rules.two_rules_clash", 1)
        self.assertEqual(bank.judge(x, {"text": x.good})[0], 1)
        self.assertEqual(bank.judge(x, {"text": f"**{x.good}**\n\n- Rule 1: one has left."})[0], .5)
        self.assertEqual(bank.judge(x, {"text": x.bad[0]})[0], 0)


if __name__ == "__main__":
    unittest.main()
