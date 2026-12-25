import unittest

from core import stack_kinds as k


class Kinds(unittest.TestCase):
    def test_the_word(self):
        for x in ("do research on headless ghidra", "Research which decompiler fits", "give me an in-depth answer", "recherchiere das"):
            self.assertTrue(k.is_research(x), x)
        for x in ("mend the research paper folder", "look at main.py", "search for the word price"):
            self.assertFalse(k.is_research(x), x)

    def test_the_count(self):
        n = {"id": 4, "what": "research java versions", "log": ["call 1: looked at https://a.b/c", "call 2: looked at https://a.b/c"]}
        self.assertIn("research-4.md", k.how(n))
        self.assertIn("Only 1 page opened", k.short(n))
        self.assertEqual(k.short(n), "")               # said once, never again


if __name__ == "__main__":
    unittest.main()
