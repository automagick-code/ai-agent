import unittest
from core.help_request import build, KEPT

class HelpTest(unittest.TestCase):
    def test_request_is_filled_and_capped(self):
        text = build("M2 test", "done", "no error", "none", "none")
        self.assertIn("M2 test", text)
        self.assertNotIn("<", text)
        self.assertLessEqual(len(text.splitlines()), 60)
        self.assertTrue(KEPT.is_file())
