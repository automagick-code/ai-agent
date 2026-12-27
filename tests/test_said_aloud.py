"""Dictation made into writing (core/said_aloud.py), the PC kept awake, the message when he looks away."""
import unittest
from types import SimpleNamespace
from unittest import mock

from core import awake, turns
from core.said_aloud import write
from web import api_notice


class Said(unittest.TestCase):
    def test_signs_he_says(self):
        for said, want in (("write hello comma world period then go on", "write hello, world. Then go on"), ("Hello, comma, world. Period. Then go on.", "Hello, world. Then go on."), ("Is that right question mark", "Is that right?"),
                           ("He said, quote, I am here, end quote, and left.", 'He said, "I am here", and left.'), ("he said quote come in unquote", 'he said "come in"'), ("first line new line second line", "first line\nSecond line"),
                           ("Dear Bob comma new paragraph thanks for the help exclamation mark", "Dear Bob,\n\nThanks for the help!")):
            self.assertEqual(write(said), want)

    def test_words_stay_words(self):
        for text in ("it took a period of time and a dash of salt", "that was in the period of the war", "the comma is missing", "I quote him often", "umbrella and hummus, her ermine", "version 1.5 and 10,000 at 5:30", "What is a colon?", "He had had enough."):
            self.assertEqual(write(text), text)

    def test_ums_and_stutters(self):
        self.assertEqual(write("Um, so I want a list, uh, of the the tools."), "So I want a list of the tools.")
        self.assertEqual(write("okay so um. I need you to uh make me a little list"), "okay so I need you to make me a little list")

    def test_names_and_off(self):
        self.assertEqual(write("ask ornith about comma", "Ornith, llama.cpp", clean=False), "ask Ornith about comma")


class Around(unittest.TestCase):
    def test_awake_as_long_as_somebody_works(self):
        before = awake._busy[0]
        gen = turns.take("", "x", lambda: iter([{"type": "content"}]))
        next(gen)
        self.assertEqual(awake._busy[0], before + 1)
        list(gen)
        self.assertEqual(awake._busy[0], before)

    def test_the_message_has_a_switch(self):
        for on, n in ((True, 1), (False, 0)):
            app = SimpleNamespace(settings=SimpleNamespace(load=lambda on=on: {"agent": {"notice.on": on}}))
            with mock.patch.object(api_notice.timers, "toast") as toast:
                api_notice.post(app, {"body": {"title": "Done", "text": "a\nb"}})
            self.assertEqual(toast.call_count, n)


if __name__ == "__main__":
    unittest.main()
