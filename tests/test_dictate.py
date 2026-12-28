"""Dictate anywhere (core/dictate.py, his wish 12-27): what he says is typed into the window in front, and only there."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import dictate, dictate_pin, options, said_orders
from web import api_voice


class Keys:
    def __init__(self):
        self.down = set()

    def GetAsyncKeyState(self, k):
        return 0x8000 if k in self.down else 0


class Desk:
    """A pretend PC with one text box in each window."""
    def __init__(self):
        self.u, self.front, self.text, self.keys, self.after = Keys(), 7, {7: "", 8: ""}, [], None

    def active(self):
        return self.front

    def kind(self, w):
        return "Shell_TrayWnd" if w == 1 else "Edit"

    def escape(self):
        return False

    def char(self, c):
        self.text[self.front] += c
        if self.after == len(self.text[self.front]):
            self.front = 8                            # another window jumps to the front

    def key(self, code, down):
        if down:
            self.keys.append(code)
            if code == 8:
                self.text[self.front] = self.text[self.front][:-1]
            elif code == 13:
                self.text[self.front] += "\n"


class Settings:
    def __init__(self):
        self.d = {"voice.signs": False}

    def load(self):
        return {"agent": self.d}


class Dictate(unittest.TestCase):
    def setUp(self):
        dictate._s.update(box="", last="", seen=[], touched=False, typing=False, where=0)
        self.desk, self.copied = Desk(), []
        self.app = SimpleNamespace(settings=Settings(), base=Path(tempfile.gettempdir()))
        for p in (mock.patch.object(dictate, "desk", lambda: self.desk), mock.patch.object(dictate, "watch"), mock.patch("core.clipboard.copy", self.copied.append), mock.patch.object(dictate.typist, "rest", lambda *a: 0)):
            p.start()
            self.addCleanup(p.stop)

    def say(self, raw, ago=0.0, asleep=False):
        opt = options.Options(self.app.settings.load())
        return api_voice.at_cursor(self.app, opt, raw, "", "chat box", ago, asleep)

    def test_types_piece_after_piece(self):
        self.say("Hello Claude.")
        got = self.say("How are you?")
        self.assertEqual(self.desk.text[7], "Hello Claude. How are you?")
        self.assertEqual(got["box"], "chat box")      # the message box of the chat stays
        self.assertNotIn(13, self.desk.keys)

    def test_enter_only_when_he_says_so(self):
        self.say("Hello there. Send it.")
        self.assertEqual(self.desk.text[7], "Hello there.\n")
        self.assertEqual(dictate._s["box"], "")
        self.say("Press enter.")
        self.assertEqual(self.desk.keys.count(13), 2)
        self.say("One. New line. Two.")
        i = len(self.desk.keys) - 1 - self.desk.keys[::-1].index(13)
        self.assertEqual(self.desk.keys[i - 1], 16)   # Shift+Enter: a chat does not send

    def test_corrects_only_its_own(self):
        self.desk.text[7] = "His own. "
        self.say("I like lama.")
        self.say("Change lama to llama.")
        self.assertEqual(self.desk.text[7], "His own. I like llama.")
        self.say("Scratch that.")
        self.say("Clear everything.")
        self.say("Scratch that.")
        self.assertEqual(self.desk.text[7], "His own. ")

    def test_after_a_click_nothing_is_taken_back(self):
        self.say("Hello there.")
        self.desk.u.down = {1}
        dictate.look(self.desk, time.monotonic())
        self.say("Scratch that.")
        self.assertEqual(self.desk.text[7], "Hello there.")

    def test_another_window_gets_nothing(self):
        now = time.monotonic()
        dictate._s["seen"] = [(now - 60, 7), (now - 1, 8)]
        self.desk.front = 8
        got = self.say("For the first window.", ago=5)
        self.assertEqual((self.desk.text[7], self.desk.text[8]), ("", ""))
        self.assertTrue(got["missed"])
        self.assertEqual(self.copied, ["For the first window."])

    def test_window_changes_while_it_types(self):
        self.desk.after = 5
        got = self.say("Hello there. Send it.")
        self.assertEqual((self.desk.text[7], self.desk.text[8]), ("Hello", ""))
        self.assertEqual(self.copied, [" there."])
        self.assertTrue(got["missed"])

    def test_the_bar_is_no_text_box(self):
        self.desk.front = 1
        self.assertTrue(self.say("Hello.")["missed"])

    def test_his_own_ways_to_say_delete(self):
        """12-27 17:43: all of these came out as text."""
        for text in ("Delete all that.", "delete all of that", "Clear all that", "Backspace everything", "delete what I just said", "and delete all that please"):
            self.assertEqual(said_orders.order(text, "x", "", True), {"box": "", "do": "", "said": "Empty again"}, text)
        for text in ("Backspace the entire line.", "Delete the entire line", "delete the whole line", "Backspace and the entire line".replace("and ", ""), "Delete the entire line, delete the entire line.", "erase that line"):
            self.assertEqual(said_orders.order(text, "x", "", True)["key"], "line", text)
        self.assertEqual(said_orders.order("Delete everything in the box", "x", "", True)["key"], "box")
        self.assertEqual(said_orders.order("Undo", "x", "", True)["key"], "undo")
        self.assertEqual(said_orders.order("delete the entire line", "one\ntwo words")["box"], "one")
        for text in ("Delete the line in the file", "Please delete everything I sent you about the garden", "He said delete all that and more", "The entire line is wrong"):
            self.assertIsNone(said_orders.order(text, "x", "", True), text)

    def test_signs_with_a_pause_before_and_behind(self):
        """12-27 17:44: "period", "comma", "quote" each alone between two pauses stood there as words."""
        self.app.settings.d["voice.signs"] = True
        for piece in ("Hello Claude.", "Comma.", "He said.", "Quote.", "Hello there.", "End quote.", "Period.", "Next one", "Exclamation point.", "New line.", "Bye"):
            self.say(piece)
        self.assertEqual(self.desk.text[7], 'Hello Claude, he said "Hello there". Next one!\nBye')

    def test_an_order_in_the_same_breath(self):
        self.say("Old words")
        self.say("I come on Monday. Scratch that. I come on Tuesday.")
        self.assertEqual(self.desk.text[7], "Old words I come on Tuesday.")
        self.say("No, not this. Delete all that. Good morning. Send it.")
        self.assertEqual(self.desk.text[7], "Good morning.\n")
        self.say("He told me to delete that file, and I did.")
        self.assertTrue(self.desk.text[7].endswith("He told me to delete that file, and I did."))

    def test_the_line_goes_by_keys(self):
        self.say("Testing dictation.")
        self.desk.keys.clear()
        self.say("Delete the entire line.")
        self.assertEqual(self.desk.keys, [35, 16, 36, 8])
        self.assertEqual(dictate._s["box"], "")

    def test_a_blank_after_a_click(self):
        self.say("Testing one line")
        dictate._s["touched"] = True
        self.say("Delete is a word")
        self.assertEqual(self.desk.text[7], "Testing one line Delete is a word")
        self.say("Scratch that")
        self.assertEqual(self.desk.text[7], "Testing one line")
        self.say("Send it")
        self.say("New sentence")
        self.assertTrue(self.desk.text[7].endswith("\nNew sentence"))

    def test_paste(self):
        self.app.settings.d["voice.put"] = "paste"
        self.say("Hello there.")
        self.assertEqual(self.copied, ["Hello there."])
        self.assertEqual(self.desk.keys, [17, 86])

    def test_places_and_other_orders(self):
        self.assertEqual(self.say("Talk to the agent.")["place"], "agent")
        self.assertEqual(self.say("Allow it.")["said"], "Typed")
        self.assertEqual(self.desk.text[7], "Allow it.")
        self.assertEqual(self.say("Go to sleep.")["do"], "sleep")
        self.assertEqual(self.say("Somebody talks.", asleep=True)["do"], "asleep")
        for text in ("Dictate anywhere.", "Dictate where my cursor is", "dictation anywhere mode", "type at the cursor"):
            self.assertEqual(said_orders.order(text)["do"], "cursor", text)
        for text in ("Talk to my agent", "Back to the agent.", "Stop dictating."):
            self.assertEqual(said_orders.order(text)["do"], "agent", text)
        for text in ("I can dictate anywhere now", "Talk to the agent about it", "Press enter"):
            self.assertIsNone(said_orders.order(text), text)

    def test_hey_agent_goes_to_the_agent(self):
        with mock.patch.object(api_voice.voice, "hear", lambda *a: "Hey agent, what time is it?"):
            got = api_voice.hear(self.app, {"body": {"sound": "", "box": "", "cursor": True}})
        self.assertEqual((got["place"], got["box"], self.desk.text[7]), ("agent", "what time is it?", ""))


class TwoWindows(Desk):
    def __init__(self):
        super().__init__()
        self.went, self.rest, self.gone = [], 9.0, set()

    def windows(self):
        return [{"id": w, "title": self.title(w), "small": False} for w in (self.front, *(x for x in (7, 8) if x != self.front))]

    def title(self, w):
        return {7: "New chat - Claude", 8: "Symphony"}.get(w, "")

    def kind(self, w):
        return "" if w in self.gone else super().kind(w)

    def idle(self):
        self.rest += .3
        return self.rest

    def focus(self, w):
        self.went.append(w)
        self.front = w
        return True


class Pinned(Dictate):
    """12-27 19:12: his words go on to Claude while he clicks through Symphony. All that holds without it holds with it, too (the tests above run once more)."""
    def setUp(self):
        super().setUp()
        self.desk = TwoWindows()
        for p in (mock.patch.object(dictate_pin.time, "sleep"),):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(dictate_pin.drop)

    def click(self):
        self.desk.u.down = {1}
        dictate.look(self.desk, time.monotonic())
        self.desk.u.down = set()

    def test_words_go_there_and_he_comes_back(self):
        self.assertEqual(self.say("Stay here.")["place"], "pin")
        self.assertEqual(dictate_pin.pin(self.desk), "Claude")
        self.desk.front = 8
        self.say("Hello Claude.")
        self.click()
        self.say("I am in the settings.")
        got = self.say("Scratch that.")
        self.assertEqual((self.desk.text[7], self.desk.text[8], self.desk.front), ("Hello Claude.", "", 8))
        self.assertEqual((got["pin"], got["missed"], self.copied), ("Claude", False, []))
        self.assertEqual(self.desk.went, [7, 8] * 3)
        self.say("One. New line. Two. Send it.")
        self.assertEqual(self.desk.text[7], "Hello Claude. One\nTwo.\n")

    def test_a_click_in_the_kept_window_counts(self):
        dictate_pin.pin(self.desk)
        self.say("Hello.")
        self.click()
        self.say("Scratch that.")
        self.assertEqual(self.desk.text[7], "Hello.")

    def test_waits_until_his_hands_rest(self):
        dictate_pin.pin(self.desk)
        self.desk.front, self.desk.rest = 8, -3.0
        self.say("Hello.")
        self.assertGreaterEqual(self.desk.rest, dictate_pin.REST)
        self.assertEqual(self.desk.text[7], "Hello.")

    def test_the_button_takes_the_window_before(self):
        dictate._s["seen"] = [(1, 7), (2, 1), (3, 8)]
        self.desk.front = 8
        self.assertEqual(dictate_pin.pin(self.desk, True), "Claude")

    def test_closed(self):
        dictate_pin.pin(self.desk)
        self.desk.front, self.desk.gone = 8, {7}
        got = self.say("Hello there.")
        self.assertTrue(got["missed"])
        self.assertEqual((self.copied, self.desk.text[8], dictate_pin.on()), (["Hello there."], "", False))

    def test_orders(self):
        for text in ("Stay here.", "Pin this window", "Lock the window", "Keep it here", "keep typing in this window", "Pin it"):
            self.assertEqual(said_orders.order(text, cursor=True)["do"], "pin", text)
        for text in ("Unpin.", "Unpin the window", "Un pin it", "Let go of the window", "Follow my cursor"):
            self.assertEqual(said_orders.order(text, cursor=True)["do"], "unpin", text)
        for text in ("Stay here until I come back", "I pin this window to the wall", "The sun"):
            self.assertIsNone(said_orders.order(text, cursor=True), text)
        self.assertEqual(said_orders.order("Sun.", cursor=True)["do"], "send")


if __name__ == "__main__":
    unittest.main()
