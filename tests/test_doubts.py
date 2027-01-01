"""Words the listener was not sure of (core/doubts.py), from the answer of whisper-server to the mark in the message box."""
import json
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import options_fixed
from core import doubts, voice, voice_joins, voice_server as vs
from core.doubts import Heard
from tests.test_voice_joins import Joins, sound
from web import api_voice, voice_again

RICH = """#!{exe}
import sys, json, http.server
if "--help" in sys.argv: sys.stderr.write("--no-language-probabilities"); sys.exit(0)
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.end_headers()
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        said = {{"text": " Delete the lama.", "segments": [{{"words": [{{"word": " Delete", "probability": .6}}, {{"word": " the", "probability": .2}}, {{"word": " la", "probability": .3}}, {{"word": "ma", "probability": .9}}, {{"word": ".", "probability": .1}}]}}]}}
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(said).encode() if b"verbose_json" in body and b"no_language" in body else b" plain")
http.server.HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), H).serve_forever()
"""


class Reads(unittest.TestCase):
    def test_every_kind_of_answer(self):
        for answer in (" Just text.", '{"text": 5}', "[1]", '{"text": "hi", "segments": [{"words": "odd"}]}', '{"text": "hi", "segments": [{"words": [{"word": "hi"}]}]}', '{"text": "hi"}'):
            self.assertEqual(doubts.read(answer).words, [], answer)
        self.assertEqual(doubts.read('{"text": "hi"}'), "hi")

    def test_which_are_marked(self):
        words = [("Delete", .6), ("the", .1), ("lama", .3), ("not", .9), ("boat", .55), ("5", .6)]
        self.assertEqual([d["word"] for d in doubts.find(words, "Delete the lama, not boat 5.")], ["Delete", "lama", "5"])
        got = doubts.find([("um", .1), ("lama", .2)], "I like llamas. Lama two", 14)
        self.assertEqual((got[0]["before"], got[0]["after"]), ("llamas", "two"))
        self.assertLessEqual(len(doubts.find([(f"word{chr(97 + n)}x", .1) for n in range(26)], " ".join(f"word{chr(97 + n)}x" for n in range(26)))), doubts.MOST)

    def test_other_choices(self):
        self.assertEqual(doubts.near("Ornit", ["Ornith", "Symphony"]), ["Ornith"])
        self.assertEqual(doubts.instead("feed the lama now".split(), "Feed the llama now.".split(), "lama"), ["llama"])
        self.assertEqual(doubts.instead("feed the lama".split(), "something else at all here".split(), "lama"), [])

    @unittest.skipIf(sys.platform == "win32", "the pretend program is a script")
    def test_the_real_way(self):
        with tempfile.TemporaryDirectory() as d:
            exe, model = Path(d) / "whisper-server", Path(d) / "m.en.bin"
            exe.write_text(RICH.format(exe=sys.executable))
            exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
            model.write_text("x")
            self.addCleanup(vs.stop)
            vs.stop()
            with mock.patch.object(vs, "exe", lambda base: exe):
                got = voice.clean(vs.hear("b", b"RIFF", model, None, 2))
            vs.stop()
        self.assertEqual((got, got.words), ("Delete the lama.", [("Delete", .6), ("the", .2), ("lama.", .3)]))


class Marks(Joins):
    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_they_follow_the_text(self):
        r = self.hear(Heard("Feed the lama and.", [("Feed", .9), ("the", .9), ("lama", .2), ("and", .9)]))
        self.assertEqual([d["word"] for d in r["doubts"]], ["lama"])
        self.hear(Heard("The boat.", [("The", .9), ("boat", .3)]))
        r = self.again(Heard("Feed the llama and not the boat.", [("Feed", .9), ("the", .9), ("llama", .9), ("and", .9), ("not", .95), ("the", .9), ("boat", .4)]))
        self.assertEqual([d["word"] for d in r["doubts"]], ["not", "boat"])      # "not" was heard only the second time
        r = self.hear("Change boat to goat.")
        self.assertEqual([d["word"] for d in r["doubts"]], ["not"])
        self.app.settings.d["voice.doubts"] = False
        self.assertEqual(self.hear(Heard("Zebra.", [("Zebra", .1)]))["doubts"], [])

    def test_a_click(self):
        self.app.settings.d["voice.names"] = "Lamar"
        self.hear(Heard("Feed the lama.", [("Feed", .9), ("the", .9), ("lama", .2)]))
        with mock.patch.object(api_voice.voice, "hear", lambda *a: ["Feed the llama.", "Feed the lame."][len(a) > 5 and a[5] > .5]):
            self.assertEqual(voice_again.other(self.app, {"body": {"word": "lama"}})["words"], ["Lamar", "llama", "lame"])
        voice_joins.drop()
        self.assertEqual(voice_again.other(self.app, {"body": {"word": "lama"}})["words"], ["Lamar"])

    def test_in_another_program_they_are_named(self):
        r = self.hear(Heard("Feed the lama.", [("Feed", .9), ("the", .9), ("lama", .2)]), True)
        self.assertEqual((r["said"], r["doubts"]), ("Typed. Not sure of: lama", []))


del Joins
if __name__ == "__main__":
    unittest.main()
