"""Words while he still talks (core/live_text.py, web/voice_live.py): typed early, made right at the pause, orders never typed."""
from unittest import mock

from core import dictate, live_text
from tests.test_dictate import Dictate
from web import api_voice, voice_live


class Live(Dictate):
    def setUp(self):
        super().setUp()
        live_text._now.update(id="", words=0, prev=[], off=False)
        p = mock.patch.object(api_voice.voice, "hear", lambda *a: self.raw)
        p.start()
        self.addCleanup(p.stop)
        self.app.settings.d["mine.who"] = "all"

    def part(self, raw, id_="1", cursor=True, box=""):
        self.raw = raw
        return voice_live.part(self.app, {"body": {"sound": "AAAA", "id": id_, "cursor": cursor, "box": box}})

    def end(self, raw, id_="1"):
        self.raw = raw
        return api_voice.hear(self.app, {"body": {"sound": "AAAA", "cursor": True, "live": id_, "box": "chat box"}})

    def test_comes_bit_by_bit_and_is_made_right(self):
        self.part("I think the")
        self.assertEqual(self.desk.text[7], "")
        self.part("I think the weather is")
        self.assertEqual(self.desk.text[7], "I think the")
        self.part("I think the weather is nice two day")
        self.assertEqual(self.desk.text[7], "I think the weather is")
        got = self.end("I think the whether is nice today.")
        self.assertEqual((self.desk.text[7], got["said"], got["box"]), ("I think the whether is nice today.", "Typed", "chat box"))
        self.part("And now the next one comes", "2")
        self.part("And now the next one comes here", "2")
        self.assertEqual(self.desk.text[7], "I think the whether is nice today. And now the next one")
        self.end("Scratch that.", "2")
        self.assertEqual(self.desk.text[7], "")       # the last piece that counts is the one before

    def test_short_orders_are_never_typed(self):
        for text in ("Scratch that", "Scratch that", "Talk to the agent", "Talk to the agent"):
            self.part(text)
        self.assertEqual(self.desk.text[7], "")
        for text in ("keep typing in this window", "keep typing in this window"):
            self.part(text, "3")
        self.assertEqual(self.end("Keep typing in this window.", "3")["place"], "pin")
        self.assertEqual(self.desk.text[7], "")

    def test_a_click_in_between(self):
        for text in ("one two three four five", "one two three four five"):
            self.part(text)
        self.desk.u.down = {1}
        dictate.look(self.desk, 1e9)
        self.desk.u.down = set()
        self.assertEqual(self.part("one two three four five six seven"), {"off": True})
        self.end("One two three four five six seven.")
        self.assertEqual(self.desk.text[7].lower(), "one two three four five six seven.")

    def test_after_a_click_with_a_blank(self):
        self.say("Hello there.")
        dictate._s["touched"] = True
        for text in ("one two three four five", "one two three four five"):
            self.part(text)
        self.end("one two three four five")
        self.assertEqual(self.desk.text[7], "Hello there. one two three four five")
        self.assertEqual(self.desk.keys.count(8), 0)

    def test_send_it(self):
        for text in ("this is what I want", "this is what I want send"):
            self.part(text)
        self.end("This is what I want. Send it.")
        self.assertEqual(self.desk.text[7], "This is what I want.\n")

    def test_in_the_message_box(self):
        self.assertEqual(self.part("how is the weather", cursor=False, box="Hello."), {})
        got = self.part("how is the weather over there", cursor=False, box="Hello.")
        self.assertEqual(got["box"].lower(), "hello. how is the weather")
        self.assertEqual(self.desk.text[7], "")

    def test_switched_off_and_pinned(self):
        self.app.settings.d["voice.live"] = False
        self.assertEqual(self.part("one two three four five"), {"off": True})


del Dictate
