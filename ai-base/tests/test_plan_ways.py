"""Four ways to make a plan, one list to count them by."""
import json
import unittest

from core import plan_cards as pc
from core import plan_text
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
            self.assertEqual(len(talks), {"fit": 2, "free+fit": 2, "best3": 4}.get(way, 1), way)
            self.assertTrue(pw.lines(way, got))
        self.assertIn("do not fit", pw.make("fit", "x", "", ask)[1])

    def test_every_way_can_be_asked(self):
        for way in pw.WAYS + pw.MINE:
            self.assertIn("Windows", pw.system(way, "Windows"))
            self.assertTrue(pw.shape(way)["required"])
        self.assertTrue(set(pw.TESTS) - set(pw.HARD) <= set(plan_try.ASKS))
        for name, (_, tests) in pw.HARD.items():
            self.assertFalse(any(t(["do it", "done"]) for t in tests.values()), name)
        card = {"card": "other", "title": "feed the cat", "blanks": {"what": "feed it"}, "done_when": "it is fed"}
        self.assertEqual(pw.lines("pieces", {"goals": [{"goal": "g", "cards": [card]}]})[0][:5], "OTHER")

    def test_a_text_is_read_whole(self):
        text = """1. Copy C:\\old to C:\\work, so that the old one is never touched. DONE WHEN: both have the same number of files.
2. **INSTALL: Ghidra 12.2**, with Java 25.
   It must run without a window.
   *Done when:* analyzeHeadless answers.
3. CHOOSE: which game first
NOTE: I took it that Windows 11 is there."""
        got = plan_text.read(text)
        self.assertEqual([len(got["steps"]), got["steps"][1]["done_when"], got["steps"][2]["done_when"]], [3, "analyzeHeadless answers.", ""])
        self.assertIn("without a window", got["steps"][1]["step"])
        plan = plan_text.plan(text, "take my game apart")
        cards = plan["goals"][0]["cards"]
        self.assertEqual([c["card"] for c in cards], ["run", "get_ready", "choose"])
        self.assertEqual((cards[1]["title"], pc.picks(cards[2])), ("Ghidra 12.2, with Java 25", True))
        self.assertIn("never touched", pc.words(cards[0]))
        self.assertIn("Windows 11", plan["note"])
        self.assertEqual(plan_text.plan("NO PLAN", "what is the capital of peru")["goals"], [])


if __name__ == "__main__":
    unittest.main()
