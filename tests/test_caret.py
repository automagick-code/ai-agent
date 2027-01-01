"""Dictating in the middle of a text that stands there already (his word 01-01 09:18): blanks on both sides, capitals, and the keys he names. A pretend text box with a real cursor."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import caret, dictate, options, said_orders
from tests.test_dictate import Desk, Settings
from web import api_voice


class Box(Desk):
    """One text box with a cursor and a marked piece: text[a:b]."""
    def __init__(self, text, a, b=None):
        super().__init__()
        self.t, self.a, self.b, self.held = text, a, a if b is None else b, set()

    def _in(self, c):
        self.t, self.a = self.t[:self.a] + c + self.t[self.b:], self.a + len(c)
        self.b = self.a

    def char(self, c):
        self._in(c)

    def key(self, code, down):
        if code in (16, 17, 18):
            return (self.held.add if down else self.held.discard)(code)
        if not down:
            return None
        self.keys.append((*sorted(self.held), code))
        if code in (8, 46) and self.a == self.b:
            step = len(self.t[:self.a]) - len(self.t[:self.a].rstrip().rsplit(" ", 1)[0]) if 17 in self.held else 1
            self.a, self.b = (max(0, self.a - step), self.b) if code == 8 else (self.a, min(len(self.t), self.b + 1))
        if code in (8, 46):
            self._in("")
        elif code == 37:
            self.a = self.b = max(0, self.a - 1)
        elif code == 32:
            self._in(" ")
        return None

    def around(self):
        return {"before": self.t[max(0, self.a - 40):self.a], "after": self.t[self.b:self.b + 3], "marked": self.a != self.b}


class Middle(unittest.TestCase):
    def setUp(self):
        dictate._s.update(box="", last="", seen=[], touched=False, typing=False, where=0, lead=None)
        self.app = SimpleNamespace(settings=Settings(), base=Path(tempfile.gettempdir()))

    def say(self, box, *raws):
        with mock.patch.object(dictate, "desk", lambda: box), mock.patch.object(dictate, "watch"), mock.patch.object(caret, "around", lambda ask=None: box.around()), mock.patch.object(dictate.typist, "line", lambda d, n: d.char("\n")), \
             mock.patch.object(dictate.dictate_pin, "write", lambda d, text, newline: d.char(text) or len(text)):
            for raw in raws:
                api_voice.at_cursor(self.app, options.Options(self.app.settings.load()), raw, "", "", 0.0, False)
        return box.t

    def test_blanks_and_capitals(self):
        for text, at, raw, want in (
                ("I like dogs", 6, "Really", "I like really dogs"), ("I like dogs", 7, "Really", "I like really dogs"), ("I like ", 7, "Dogs", "I like dogs"), ("I like", 6, "Dogs", "I like dogs"),
                ("It is done.", 11, "Now the rest", "It is done. Now the rest"), ("It is done. ", 12, "now the rest", "It is done. Now the rest"), ("", 0, "Hello", "Hello"), ("See (", 5, "Page two", "See (page two"),
                ("Dear Ann\n", 9, "Thanks", "Dear Ann\nThanks"), ("I like dogs", 11, ", and cats", "I like dogs, and cats"), ("He said", 7, "I know", "He said I know"), ("the cat sat", 4, "USB", "the USB cat sat")):
            self.setUp()
            self.assertEqual(self.say(Box(text, at), raw), want, (text, at, raw))

    def test_marked_words_are_replaced(self):
        self.assertEqual(self.say(Box("I like big dogs", 7, 10), "Small"), "I like small dogs")

    def test_it_goes_on_in_the_middle(self):
        self.assertEqual(self.say(Box("I like dogs", 6), "Really", "big"), "I like really big dogs")

    def test_an_empty_box_with_a_hint(self):
        box = Box("", 0)
        box.around = lambda: {"before": "", "after": "Rep", "marked": False}
        self.assertEqual(self.say(box, "Hello"), "Hello")

    def test_keys(self):
        self.assertEqual(self.say(Box("onetwo", 3), "Press space."), "one two")
        self.assertEqual(self.say(Box("onetwo", 3), "Space."), "one two")
        self.assertEqual(self.say(Box("one  two", 4), "Delete."), "one two")
        self.assertEqual(self.say(Box("one   two", 4), "press delete two times"), "one two")
        self.assertEqual(self.say(Box("one two", 7), "press backspace twice"), "one t")
        self.assertEqual(self.say(Box("one big two", 4, 8), "delete that"), "one two")
        self.assertEqual(self.say(Box("one big two", 4), "delete that"), "one big two")      # nothing is marked

    def test_in_a_sentence_they_are_words(self):
        for raw in ("There is no space left", "press the space bar when you are ready", "delete it if you like"):
            self.assertIsNone(said_orders.order(raw, "", "", True), raw)
        self.assertIsNone(said_orders.order("space", "We need more", "more", True))

    def test_it_never_waits_for_a_slow_program(self):
        import time
        self.assertIsNone(caret.around(lambda: time.sleep(2)))
        self.assertIsNone(caret.around(lambda: 1 / 0))


if __name__ == "__main__":
    unittest.main()
