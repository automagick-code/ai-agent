"""Orders by voice (core/said_orders.py) and what the page gets back (web/api_voice.py)."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import options_fixed
from core import options, said_aloud, talking
from core.said_orders import ends_with_send, join, order, woke
from web import api_voice


class App:
    def __init__(self, **agent):
        self.now = {"agent": agent}
        self.settings = SimpleNamespace(load=lambda: self.now, change=lambda fn: self.now.update(fn(self.now["agent"])))

    def told(self, raw, box="", last="", asleep=False):
        opt = options.Options(self.now)
        return api_voice.told(self, opt, raw, str(opt("voice.names") or ""), box, last, asleep)


class Orders(unittest.TestCase):
    def test_the_box_is_changed(self):
        box = "Buy milk. I need a lama for the desk"
        for said, want in (("Backspace ten words.", ""), ("backspace two words", "Buy milk. I need a lama for"), ("Delete the last word.", "Buy milk. I need a lama for the"), ("Change lama to llama.", "Buy milk. I need a llama for the desk"),
                           ("Delete the last sentence.", "Buy milk."), ("Clear everything", ""), ("Change desk to D E S K S", "Buy milk. I need a lama for the Desks")):
            self.assertEqual(order(said, box)["box"], want, said)
        self.assertEqual(order("Scratch that.", box, "I need a lama for the desk")["box"], "Buy milk.")

    def test_text_stays_text(self):
        for said in ("make a list with colors", "change the oil to 5W30", "I will send it", "stop the timer", "read the file", "Fix the page with buttons", "clear skies today", "delete the old folder", "Learn"):
            self.assertIsNone(order(said, "a box with words"), said)

    def test_send(self):
        self.assertEqual(order("Okay, send it.", "x")["do"], "send")
        self.assertEqual(ends_with_send("Buy milk. Send it."), "Buy milk.")
        self.assertEqual(ends_with_send("Buy milk, send it."), "Buy milk")
        for said in ("I will send it.", "Tell Bob to send it", "Send it."):
            self.assertIsNone(ends_with_send(said), said)

    def test_the_wake_words(self):
        for raw, want in (("Hey, Agent.", ""), ("Hey agent, what time is it?", "what time is it?"), ("Okay hey agents write this", "write this"), ("I told him hey agent is a silly name", None), ("Hey age", None)):
            self.assertEqual(woke(raw, "hey agent"), want, raw)
        self.assertIsNone(woke("anything", ""))


class Page(unittest.TestCase):
    def test_a_message_in_pieces(self):
        app, box, last = App(), "", ""
        for raw in ("I need a list.", "Of tools, comma", "And colors. Period.", "Then print it."):
            r = app.told(raw, box, last)
            box, last = r["box"], r["last"]
        self.assertEqual(box, "I need a list of tools, and colors. Then print it")
        self.assertEqual(app.told("scratch that", box, last)["box"], "I need a list of tools, and colors.")
        r = app.told("Quickly, send it.", box, last)
        self.assertEqual((r["box"], r["do"]), (box + " quickly", "send"))

    def test_asleep_only_the_wake_words_count(self):
        r = App().told("Send it.", "text", asleep=True)
        self.assertEqual((r["box"], r["do"], r["raw"]), ("text", "asleep", ""))
        r = App().told("Hey agent, buy milk.", "", asleep=True)
        self.assertTrue(r["woke"])
        self.assertEqual(r["text"], "buy milk")

    def test_a_learned_word_is_kept(self):
        app = App()
        self.assertIn("Ornith", app.told("Learn the word O R N I T H")["said"])
        self.assertEqual(app.told("ask ornith now")["text"], "ask Ornith now")

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_all_off(self):
        app = App(**{"voice.orders": False, "voice.signs": False, "voice.tidy": "off"})
        self.assertEqual(app.told("Send it.")["do"], "")
        self.assertEqual(app.told("I need a list. Of tools.")["text"], "I need a list. Of tools.")

    def test_only_his_signs(self):
        for raw, want in (("I was. Just thinking. About the USB stick.", "I was just thinking about the USB stick"), ("make a little. A little list thing", "make a little list thing"), ("it costs 2.50, or more", "it costs 2.50 or more"), ("Is that right?", "Is that right?")):
            self.assertEqual(said_aloud.write(raw, "", True, True), want)
        self.assertEqual(join("One.", "Two", True), "One. Two")


class Talk(unittest.TestCase):
    """Back and forth: he talks into its answer, and it answers short."""

    def test_its_own_voice_is_no_word_of_his(self):
        reads = "The tests pass now. I will make the page next, with three buttons on it."
        for raw, own in (("the tests pass now I will", True), ("make the page next with the buttons", True), ("three buttons", True), ("no make it with four colors please", False), ("wait what about the login screen", False), ("stop", True)):
            self.assertIs(talking.echo(raw, reads), own, raw)

    def test_the_route(self):
        app = App()
        app.base = Path("nowhere")
        sound = {"sound": "", "box": "", "last": "", "spoken": "The tests pass now."}
        for raw, box, into in (("The tests pass now.", "", False), ("Please look at the other file.", "Please look at the other file", True), ("Stop.", "", False)):
            with mock.patch.object(api_voice.voice, "hear", return_value=raw):
                got = api_voice.hear(app, {"body": sound})
            self.assertEqual((got["box"], got["into"], got["raw"]), (box, into, raw))
        app.now["agent"]["voice.barge"] = False
        with mock.patch.object(api_voice.voice, "hear", return_value="Please look at the other file."):
            self.assertEqual(api_voice.hear(app, {"body": sound})["do"], "asleep")

    def test_only_a_talk_gets_the_note(self):
        talking.heard("c", True)
        self.assertIn("read aloud", talking.under("c"))
        talking.heard("c", False)
        self.assertEqual((talking.under("c"), talking.under("other")), ("", ""))


if __name__ == "__main__":
    unittest.main()
