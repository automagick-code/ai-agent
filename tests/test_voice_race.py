"""Which one is best for my voice (core/voice_race.py), with pretend models. And the bigger model for the second listening."""
import base64
import tempfile
import time
import unittest
from array import array
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import my_voice, voice, voice_race
from web import api_voice_race, voice_again
from tests.test_voice_joins import Joins

WAV = my_voice.write(array("h", bytes(32000)))


class Race(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.app = SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: {"agent": {"voice.names": "Ornith"}}))
        for p in (mock.patch.object(voice, "models", lambda b: ["small", "best"]), mock.patch.object(voice, "program", lambda b: "x"), mock.patch.object(voice, "hear", self.hear), mock.patch.object(voice_race.voice_server, "stop")):
            p.start()
            self.addCleanup(p.stop)

    def hear(self, base, sound, model="", names=""):
        if model == "best":
            time.sleep(.06)
        return "Keep the boats, don't sell 12." if model == "best" else "Keep the goats, do not sell twelve."

    def post(self, **body):
        api_voice_race.post(self.app, {"body": body})
        for _ in range(200):
            if not voice_race._state["running"]:
                break
            time.sleep(.02)
        return api_voice_race.get(self.app, {})

    def test_seconds_and_words(self):
        sound = [{"text": "Keep the boats (stop here), do not sell twelve.", "sound": base64.b64encode(WAV).decode()}]
        got = self.post(sounds=sound, keep=True)
        small, big = got["rows"]
        self.assertEqual((small["wrong"], small["of"], small["miss"], big["wrong"], got["best"], got["kept"]), (1, 7, ["boats \u2192 goats"], 0, "best", 1))
        self.assertGreater(big["seconds"], small["seconds"])
        self.assertEqual(len(self.post(again=True)["rows"]), 2)
        voice_race.forget(self.base)
        self.assertEqual(voice_race.kept(self.base), [])
        self.assertRaises(ValueError, api_voice_race.post, self.app, {"body": {"again": True}})
        self.assertRaises(ValueError, api_voice_race.post, self.app, {"body": {"sounds": [{"text": "x", "sound": "AAAA"}]}})

    def test_the_words(self):
        self.assertEqual(voice_race.compare("Send an e-mail at twenty three", "send an email at 23")["wrong"], 0)
        self.assertEqual(voice_race.compare("one two three", "")["wrong"], 3)
        self.assertIn("Ornith", voice_race.lines("Ornith")[-1])
        rows = [{"id": "a", "rate": 5, "seconds": 1}, {"id": "b", "rate": 4, "seconds": 5}, {"id": "c", "error": "x"}]
        self.assertEqual((voice_race.best(rows), voice_race.best([{"id": "a", "rate": 9, "seconds": 1}, rows[1]]), voice_race.best([])), ("a", "b", ""))


class Second(Joins):
    def test_the_bigger_model_only_the_second_time(self):
        self.app.settings.d["voice.second"] = "best"
        for here, want in ((["small", "best"], ("best", True)), (["small"], ("small", False))):
            self.box, used = "", []
            self.hear("One of the.")
            self.hear("Boats.")
            with mock.patch.object(voice, "models", lambda b, h=here: h), mock.patch.object(voice, "hear", lambda *a, u=used: (u.append((a[2], a[6])), "One of the boats.")[1]):
                voice_again.again(self.app, {"body": {"box": self.box, "talk": "t"}})
            self.assertEqual(used, [want])


del Joins
if __name__ == "__main__":
    unittest.main()
