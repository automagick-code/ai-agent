"""Why a step did not work, in plain words for him (core/why_not.py). His word 12-29 00:24."""
import unittest

from core import why_not


class Why(unittest.TestCase):
    def test_a_fault_is_not_his_permissions(self):
        self.assertEqual(why_not.say("The browser did not finish this in time. Look at the page (op read) before you do anything again."), "the browser took too long (not your permissions)")
        self.assertIn("no page before it", why_not.say("There is no page before this one in this tab. Use op open with the address."))

    def test_his_permissions_are_named(self):
        for said, codes in (("NOT RUN: the user did not allow this.", ()), ("anything", ["refused"]), ("", ["refused"])):
            self.assertTrue(why_not.say(said, codes).startswith("your permissions or settings held it back"), said)

    def test_words_for_the_model_are_left_out(self):
        self.assertEqual(why_not.say("Use op find first."), "")
        self.assertEqual(why_not.say(""), "")
        self.assertEqual(why_not.say("ERROR: The disk is full. Try again."), "the disk is full (not your permissions)")


if __name__ == "__main__":
    unittest.main()
