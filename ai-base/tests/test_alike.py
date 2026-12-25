import unittest

from core import alike

LONG = ("When reviewing a big spec vs a big codebase, map each spec section to a code module explicitly rather than "
        "eyeballing - the report is only credible if the gaps are concrete and grounded in files I actually read.")
SHORT = ("When reviewing a big spec vs a big codebase, map each spec section to a code module explicitly - the report is "
         "only credible if gaps are concrete and grounded in files actually read.")


class Alike(unittest.TestCase):
    def check(self, a, b):
        x, y = alike.parts(a), alike.parts(b)
        return alike.same(x, y), alike.close(x, y) > 0

    def test_a_copy_in_other_words(self):
        self.assertEqual(self.check(LONG, SHORT), (True, True))
        self.assertTrue(self.check("Run the tests from ai-base. (2026-12-16)", "run the tests from ai-base")[0])

    def test_what_differs_in_one_thing_is_never_a_copy(self):
        for a, b in (("the server uses port 8765 for the local window", "the server uses port 8766 for the local window"),
                     ("do not delete the big Models folder on drive C", "delete the big Models folder on drive C"),
                     ("save every nightly backup on the blue drive before updating", "save every nightly backup on the red drive before updating"),
                     ("the window process starts the model server process first", "the model server process starts the window process first"),
                     ("always use cmd syntax when running project commands", "always use PowerShell syntax when running project commands")):
            self.assertEqual(self.check(a, b), (False, True), a)

    def test_other_subjects_are_left_alone(self):
        self.assertEqual(self.check("the server uses port 8765", "the user likes short answers"), (False, False))
