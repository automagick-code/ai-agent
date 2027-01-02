import unittest
from unittest import mock

from core import stack
from core import stack_kinds as k


class Kinds(unittest.TestCase):
    def test_the_word(self):
        for x in ("do research on headless ghidra", "Research which decompiler fits", "give me an in-depth answer", "recherchiere das"):
            self.assertTrue(k.is_research(x), x)
        for x in ("mend the research paper folder", "look at main.py", "search for the word price"):
            self.assertFalse(k.is_research(x), x)

    def test_a_folder_called_research_is_no_wish(self):
        self.assertFalse(k.is_research("Hardware Deal Tracker: read research/deals.md and look at the shops"))
        self.assertTrue(k.is_research("do research, notes in research/deals.md"))

    def test_a_known_way_needs_no_more_pages(self):
        self.assertTrue(k.known_way("Look for deals. Follow the workflow in the file C:/x/deals.md, one step after the other", False))
        self.assertTrue(k.known_way("Hardware Deal Tracker: research/deals.md", True))
        self.assertFalse(k.known_way("do some research on graphics cards every Monday", True))
        self.assertFalse(k.known_way("research graphics cards", False))

    def test_a_timed_job_is_not_sent_for_more(self):
        import tempfile
        from core import stack_chat, timers
        with tempfile.TemporaryDirectory() as d:
            for chat, wanted in ((f"{timers.MARK}3-1", ""), ("c1", "Only 0 pages")):
                fit = stack_chat.Fit(d, chat, 32000)
                fit.s.say("Look for deals. Research: ebay")
                no = fit.s.number(fit.s.here)
                self.assertIn(wanted, fit.few_pages({"step": no, "result": "done"}))
                self.assertEqual(bool(fit.usual(fit.s.here)), bool(wanted))

    def test_one_report_for_all_steps(self):
        s = stack.Stack(how=k.how)
        s.say("do research on headless ghidra")
        said = s.tool("add_steps", {"steps": [{"what": "research the versions of java"}, {"what": "research the commands"}, {"what": "write the report"}]})
        self.assertIn("headless-ghidra", said)
        self.assertNotIn("report-2.md", said)
        self.assertIn("only a part of it", said)

    def test_how_much_in_words(self):
        for text, want in (("do a little research on x", (3, 15)), ("research x", (10, 60)), ("do extensive in depth research on x", (25, 120)), ("research x in depth, 40 pages", (40, 120)), ("do some research on deep learning", (10, 60))):
            self.assertEqual(k.wanted(text, 10, 60), want, text)

    def test_the_count(self):
        n = {"id": 4, "what": "research java versions", "log": ["call 1: looked at https://a.b/c", "call 2: looked at https://a.b/c"]}
        self.assertIn("-notes.md", k.how(n))
        self.assertIn("Only 1 page opened", k.short(n))
        self.assertEqual(k.short(n), "")               # said once, never again

    def test_his_settings(self):
        n = {"id": 4, "what": "research java versions", "log": [f"looked at https://a.b/{i}" for i in range(9)]}
        self.assertIn("about 25 different pages", k.how(n, 25, 30))
        self.assertIn("30 minutes", k.how(n, 25, 30))
        self.assertIn("Only 9 pages opened", k.short(n, 25))
        self.assertEqual(k.how({"id": 1, "what": "write a page"}, 25, 30), "")


    def test_what_he_says_in_the_message_counts(self):
        n = {"id": 4, "what": "do research on java, read 25 pages, at most 90 minutes", "log": ["looked at https://a.b/1"] * 3}
        self.assertIn("about 25 different", k.how(n))
        self.assertIn("take 90 minutes", k.how(n))
        self.assertIn("about 25 are wanted", k.short(n))
        self.assertEqual(k.how(n, rules="Mine: {pages} {odd}"), "Mine: 25 {odd}")

    def test_the_time_is_said_once_and_a_night_does_not_count(self):
        n, now = {"id": 4, "what": "research java versions"}, [1000.0]
        with mock.patch.object(k.time, "time", lambda: now[0]):
            self.assertEqual(k.late(n, 30), "")
            now[0] += 8 * 3600                         # the app was closed
            self.assertEqual(k.late(n, 30), "")
            said = []
            for _ in range(10):
                now[0] += 300
                said.append(k.late(n, 30))
        self.assertEqual([bool(s) for s in said], [False] * 3 + [True] + [False] * 6)
        self.assertIn("30 minutes for this research are over", said[3])


if __name__ == "__main__":
    unittest.main()
