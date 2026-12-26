"""Four ways to make a plan, one list to count them by."""
import unittest

from core import plan_cards as pc
from tasks import plan_try, plan_ways as pw


class Ways(unittest.TestCase):
    def test_the_app_sees_the_kind(self):
        for text, k in (("Install Ghidra with winget", "get_ready"), ("Research which decompiler fits", "research"), ("Write a script that copies the folder", "coding"), ("Run the script every friday evening", "timer"),
                        ("Rename all pictures", "run"), ("Write the long explanation", "write"), ("Pick the best one", "choose"), ("Have a nice day", "")):
            self.assertEqual(pw.kind(text), k, text)

    def test_what_the_app_puts_in_counts(self):
        plan = {"steps": [{"step": "Find out how it is done", "done_when": "x"}, {"step": "Install Ghidra", "done_when": "it starts"}]}
        test = pw.TESTS["decompile"]["the help is read before it is used"]
        self.assertFalse(test(pw.lines("free", plan)))
        self.assertTrue(test(pw.lines("free+app", plan)))

    def test_every_way_can_be_asked(self):
        for way in pw.WAYS:
            self.assertIn("Windows", pw.system(way, "Windows"))
            self.assertTrue(pw.shape(way)["required"])
        self.assertIn("- other:", pw.system("pieces+free", ""))
        self.assertNotIn("other", pc.CARDS)
        self.assertTrue(set(pw.TESTS) <= set(plan_try.ASKS))
        card = {"card": "other", "title": "feed the cat", "blanks": {"what": "feed it"}, "done_when": "it is fed"}
        self.assertEqual(len(pw.lines("pieces+free", {"goals": [{"goal": "g", "cards": [card]}]})), 1)


if __name__ == "__main__":
    unittest.main()
