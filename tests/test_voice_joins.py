"""He stops to think in the middle of a sentence (core/voice_joins.py, web/voice_again.py, core/tidy.py): the pieces become one sentence again. A pretend listener."""
import base64
import unittest
from array import array
from unittest import mock

from core import options_fixed
from core import dictate, my_voice, tidy, voice_joins
from core.said_aloud import write
from tests.test_dictate import Dictate
from web import api_voice, voice_again


def sound(seconds=2.0):
    return base64.b64encode(my_voice.write(array("h", bytes(int(seconds * 16000) * 2)))).decode()


class Rules(unittest.TestCase):
    def test_stops_of_a_pause(self):
        for said, want in (("The ones that have a. possibility on a benchmark. of beating it.", "The ones that have a possibility on a benchmark of beating it."), ("So. You know it.", "So, you know it."), ("I'm. Going home. Then I sleep.", "I'm going home. Then I sleep."),
                           ("That is what it is for. Then go.", "That is what it is for. Then go."), ("Mr. Smith came. Of course he did.", "Mr. Smith came. Of course he did."), ("I want... to go.", "I want to go."), ("open main. py now", "open main. py now")):
            self.assertEqual(tidy.stops(said), want)
        self.assertEqual(tidy.stops("Use it. llama.cpp is good.", ["llama.cpp"]), "Use it. llama.cpp is good.")

    def test_stutters(self):
        for said, want in (("I want to I want to go home", "I want to go home"), ("Th- the file, I wan- I want it", "The file, I want it"), ("it was, you know, good", "it was good"), ("do you know it", "do you know it"), ("call five five one two one two", "call five five one two one two"),
                           ("no no don't do it", "no no don't do it"), ("it is very very good", "it is very very good"), ("we use pre- and postwar", "we use pre- and postwar"), ("delete the, delete the file", "delete the file")):
            self.assertEqual(write(said), want)
        self.assertEqual(write("um the the file. of mine", tidied=False), "um the the file. Of mine")


class Joins(Dictate):
    def setUp(self):
        super().setUp()
        voice_joins.drop()
        self.says, self.asked = [], []
        p = mock.patch.object(api_voice.voice, "hear", lambda base, sound, model="", names="", before="", *more: (self.asked.append((round(len(sound) / 32000, 1), before)), self.says.pop(0))[1])
        p.start()
        self.addCleanup(p.stop)
        self.app.settings.d["mine.who"] = "all"
        self.box, self.last = "", ""

    def hear(self, raw, cursor=False, seconds=2.0, **more):
        self.says.append(raw)
        r = api_voice.hear(self.app, {"body": {"sound": sound(seconds), "box": self.box, "last": self.last, "talk": "t", "still": 1.1, "cursor": cursor, **more}})
        self.box, self.last = r["box"], r["last"]
        return r

    def again(self, raw=None, cursor=False):
        self.says += [raw] if raw else []
        r = voice_again.again(self.app, {"body": {"box": self.box, "talk": "t", "cursor": cursor}})
        self.box, self.last = r.get("box", self.box), r.get("last", self.last)
        return r

    def test_the_sentence_becomes_whole(self):
        self.assertFalse(self.hear("It would be nice to have a.").get("again"))
        r = self.hear("Possibly on a benchmark.")
        self.assertTrue(r["again"])
        self.assertEqual(self.box, "It would be nice to have a possibly on a benchmark.")
        self.assertEqual(self.asked[1][1], "It would be nice to have a")        # the listener knows what came before
        self.again("It would be nice to have a possibility on a benchmark.")
        self.assertEqual(self.box, "It would be nice to have a possibility on a benchmark.")
        self.assertAlmostEqual(self.asked[2][0], 2.4, delta=.1)                 # both, without most of the silence
        self.assertEqual(self.again(), {})                                      # once is enough
        self.assertEqual(self.hear("Scratch that.")["box"], "It would be nice to have a")

    def test_what_he_changed_stays(self):
        self.hear("One of the.")
        self.hear("Boats.")
        self.box = "One of my boats."
        self.assertEqual(self.again(), {})
        self.assertFalse(self.hear("It is red.").get("again"))

    def test_period_and_orders_end_it(self):
        self.hear("I need a list, period.")
        self.assertFalse(self.hear("Then go on.").get("again"))
        self.hear("Change list to table.")
        self.assertEqual(self.box, "I need a table. Then go on.")
        self.assertFalse(self.hear("And more.").get("again"))

    def test_send_waits_for_the_better_text(self):
        self.hear("Print the.")
        self.says += ["Pig list. Send it.", "Print the big list. Send it."]
        r = api_voice.hear(self.app, {"body": {"sound": sound(), "box": self.box, "last": self.last, "talk": "t"}})
        self.assertEqual((r["box"], r["do"]), ("Print the big list.", "send"))
        self.box = ""
        self.hear("Print the.")
        self.says += ["Pig list. Send it.", "Print the big list. Sun."]
        r = api_voice.hear(self.app, {"body": {"sound": sound(), "box": self.box, "last": self.last, "talk": "t"}})
        self.assertEqual((r["box"], r["do"]), ("Print the pig list.", "send"))

    def test_a_bad_second_listening_is_not_taken(self):
        self.hear("I have a list of ten things to do and.")
        self.hear("Nine of them are done already.")
        box = self.box
        self.assertEqual(self.again("Thank you."), {})
        self.assertEqual(self.box, box)

    def test_too_long_for_one_go(self):
        self.hear("This is long and.", seconds=20)
        self.assertFalse(self.hear("Of course it goes on.", seconds=10).get("again"))
        self.assertEqual(self.box, "This is long and of course it goes on.")

    def test_as_i_said_it(self):
        r = self.hear("I want I want the um the list.")
        self.assertEqual((r["box"], r["asis"]), ("I want the list.", "I want I want the um the list."))
        r = self.hear("And a table.")
        self.assertEqual(r["asis"], "I want I want the um the list. And a table.")
        self.assertEqual(self.hear("As I said it.")["box"], "I want I want the um the list. And a table.")

    def test_it_stays_when_he_changes_a_word_by_hand(self):
        r = self.hear("I want I want the lama.")
        self.box = "I want the llama."
        r = self.hear("And a table.", asis=r["asis"])
        self.assertEqual(r["asis"], "I want I want the lama. And a table.")
        self.box = ""
        self.assertEqual(self.hear("New one.", asis="old words")["asis"], "")

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_switched_off(self):
        self.app.settings.d.update({"voice.join": False, "voice.tidy": "off"})
        self.hear("Um the.")
        self.assertFalse(self.hear("List.").get("again"))
        self.assertEqual(self.box, "Um the. List.")

    def test_in_another_program(self):
        self.box = "chat box"
        self.hear("It would be nice to have a.", True)
        self.assertTrue(self.hear("Possibly on a benchmark.", True)["again"])
        self.again("It would be nice to have a possibility on a benchmark.", True)
        self.assertEqual(self.desk.text[7], "It would be nice to have a possibility on a benchmark.")
        self.hear("Scratch that.", True)
        self.assertEqual(self.desk.text[7], "It would be nice to have a")
        dictate._s["touched"] = True                  # he clicked
        self.assertFalse(self.hear("New thing.", True)["again"])
        self.says += ["Um press it. Send it.", "New thing. Um press it. Send it."]
        api_voice.hear(self.app, {"body": {"sound": sound(), "box": "", "talk": "t", "cursor": True}})
        self.assertTrue(self.desk.text[7].endswith("Press it.\n"))

    def test_as_i_said_it_in_another_program(self):
        self.hear("I want I want the list.", True)
        self.assertEqual(self.desk.text[7], "I want the list.")
        self.hear("As I said it.", True)
        self.assertEqual(self.desk.text[7], "I want I want the list.")

    def test_the_model_in_another_program(self):
        self.app.settings.d["voice.tidy"] = "model"
        with mock.patch.object(voice_again, "by_model", side_effect=lambda app, t, n: t.replace("I went, I drove", "I drove")):
            self.assertTrue(self.hear("I went, I drove home.", True)["again"])
            self.assertEqual(self.desk.text[7], "I went, I drove home.")        # at once
            self.again(cursor=True)
            self.assertEqual(self.desk.text[7], "I drove home.")                # and then better
            self.assertEqual(self.again(cursor=True), {"said": ""})
            self.says += ["I went, I drove back. Send it.", "I drove home. I went, I drove back. Send it."]
            api_voice.hear(self.app, {"body": {"sound": sound(), "box": "", "talk": "t", "cursor": True}})
        self.assertEqual(self.desk.text[7], "I drove home. I drove back.\n")

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_with_the_clipboard_it_is_put_there_once(self):
        self.app.settings.d["voice.put"] = "paste"
        with mock.patch.object(dictate, "_paste", lambda d, t: d.char(t)):
            self.hear("One of the.", True)
            self.says += ["Boat.", "One of the boats."]
            r = api_voice.hear(self.app, {"body": {"sound": sound(), "box": "", "talk": "t", "cursor": True}})
        self.assertEqual((self.desk.text[7], r["again"]), ("One of the boats.", False))


del Dictate
if __name__ == "__main__":
    unittest.main()
