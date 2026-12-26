"""Four ways to make a plan, one list to count them by."""
import json
import unittest

from core import plan_cards as pc
from tasks import plan_try, plan_ways as pw


class Ways(unittest.TestCase):
    def test_the_app_sees_the_kind(self):
        for text, k in (("Install Ghidra with winget", "get_ready"), ("Research which decompiler fits", "research"), ("Write a script that copies the folder", "coding"), ("Run the script every friday evening", "timer"),
                        ("Rename all pictures", "run"), ("Write the long explanation", "write"), ("Pick the best one", "choose"), ("Have a nice day", ""), ("USE: take-apart on game.exe", "use"), ("3. INSTALL: Ghidra", "get_ready"), ("Use the old file", "")):
            self.assertEqual(pw.kind(text), k, text)

    def test_what_the_app_puts_in_counts(self):
        plan = {"steps": [{"step": "Find out how it is done", "done_when": "x"}, {"step": "Install Ghidra", "done_when": "it starts"}]}
        test = pw.TESTS["decompile"]["the help is read before it is used"]
        self.assertFalse(test(pw.lines("free", plan)))
        self.assertTrue(test(pw.lines("free+app", plan)))

    def test_pieces_that_do_not_fit(self):
        def c(title, needs, gives):
            return {"card": "run", "title": title, "needs": needs, "gives": gives}
        plan = {"here": ["small.exe"], "goals": [{"cards": [c("use", ["Ghidra", "small.exe"], ["C text"])]}, {"cards": [c("get", [], ["ghidra 12"]), c("read", ["the C text", "Ghidra"], [])]}]}
        self.assertEqual(pw.loose(plan), ['1.1 "use" needs "Ghidra"'])

    def test_my_ways_with_a_pretend_model(self):
        card = {"card": "run", "title": "do it", "blanks": {"what": "x", "on": "y", "with": "z"}, "done_when": "done", "needs": ["ghidra"], "gives": ["text"]}
        plan = {"project": "p", "asked": [], "rules": [], "goals": [{"goal": "g", "covers": [], "cards": [card]}], "note": ""}
        for way in pw.MINE:
            talks = []

            def ask(talk, shape, think=None):
                talks.append(talk)
                if shape is None:
                    return {"think": "", "text": "1. do it"}
                if "steps" in shape["properties"]:
                    return {"think": "", "text": json.dumps({"here": [], "project": "p", "note": "", "steps": [{"step": "Install it", "done_when": "x", "needs": ["ghidra"], "gives": []}]})}
                need = shape["required"]
                return {"think": "", "text": json.dumps({"why": "w", "plan": 2} if "plan" in need else {"means": "m", "wishes": [], "notes": [], "changes": [{"do": "add_before", "at": "1.1", "why": "w", "cards": [card]}]} if "changes" in need else plan)}
            got, notes = pw.make(way, "do it", "Windows", ask)
            self.assertEqual(len(talks), {"fit": 2, "free+fit": 2, "draft": 2, "bundle": 2, "rehearse": 2, "best3": 4}.get(way, 1), way)
            self.assertTrue(pw.lines(way, got))
        self.assertIn("do not fit", pw.make("fit", "x", "", ask)[1])

    def test_every_way_can_be_asked(self):
        for way in pw.WAYS + pw.MINE:
            self.assertIn("Windows", pw.system(way, "Windows"))
            self.assertTrue(pw.shape(way)["required"])
        self.assertIn("- other:", pw.system("pieces+free", ""))
        self.assertNotIn("other", pc.CARDS)
        self.assertTrue(set(pw.TESTS) - set(pw.HARD) <= set(plan_try.ASKS))
        for name, (_, tests) in pw.HARD.items():
            self.assertFalse(any(t(["do it", "done"]) for t in tests.values()), name)
        card = {"card": "other", "title": "feed the cat", "blanks": {"what": "feed it"}, "done_when": "it is fed"}
        self.assertEqual(len(pw.lines("pieces+free", {"goals": [{"goal": "g", "cards": [card]}]})), 1)


if __name__ == "__main__":
    unittest.main()
