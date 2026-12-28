"""Only my voice (core/my_voice.py, voice_match.py, ear_model.py): the cutting and the reckoning with made-up voices, and what the listener then gets. No real model: a voice is a tone, its row of numbers is read off the tone."""
import base64
import hashlib
import io
import json
import math
import tempfile
import unittest
from array import array
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import dictate, ear_model, my_voice, options, say, voice, voice_match, voice_stay
from core.store import JsonStore
from web import api_voice

RATE = 16000
HIM, TV = 200, 1000                                   # the tone of each voice
PRETEND = '''import json, sys
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    ask = json.loads(line)["pcm"]
    print(json.dumps({"error": "bad"} if ask == [""] else {"v": [[1.0, float(len(p))] for p in ask]}), flush=True)
'''


def tone(hz, seconds, loud=3000):
    return array("h", (int(loud * math.sin(2 * math.pi * hz * i / RATE)) for i in range(int(seconds * RATE))))


def quiet(seconds):
    return array("h", bytes(int(seconds * RATE) * 2))


def join(*pieces):
    out = array("h")
    for p in pieces:
        out.extend(p)
    return out


def row(pcm):
    """The share of his tone in it: HIM = [1, 0], TV = [0, 1]."""
    cross = sum((a < 0) != (b < 0) for a, b in zip(pcm, pcm[1:])) / (len(pcm) / RATE) / 2
    x = min(1.0, max(0.0, (cross - HIM) / (TV - HIM)))
    return [math.cos(x * math.pi / 2), math.sin(x * math.pi / 2)]


def voices(pieces):
    return [row(p) for p in pieces]


class Reckoning(unittest.TestCase):
    def sift(self, *pieces, strict=5):
        return voice_match.sift(join(*pieces), voices, [[1.0, 0.0]] * 3, strict)

    def test_the_television_behind_him_goes(self):
        got = self.sift(tone(HIM, 3), quiet(.5), tone(TV, 4), quiet(.4))
        self.assertEqual(got["whose"], "mixed")
        (a, b), = voice_match.spans(got["parts"], True, int(7.9 * RATE))
        self.assertEqual(a, 0)
        self.assertAlmostEqual(b / RATE, 3.25, delta=.1)
        (a, b), = voice_match.spans(got["parts"], False, int(7.9 * RATE))
        self.assertAlmostEqual(a / RATE, 3.25, delta=.1)
        self.assertEqual(b, int(7.9 * RATE))

    def test_whole_pieces(self):
        self.assertEqual(self.sift(quiet(.3), tone(HIM, 5))["whose"], "mine")
        self.assertEqual(self.sift(tone(HIM, 2, 200), quiet(.4), tone(HIM, 2, 9000))["whose"], "mine")      # near and far
        self.assertEqual(self.sift(tone(TV, 5))["whose"], "other")
        self.assertEqual(self.sift(quiet(2))["whose"], "none")
        self.assertEqual([self.sift(tone(hz, .8))["whose"] for hz in (HIM, 828, TV)], ["mine", "unsure", "other"])

    def test_one_part_that_is_off_makes_no_hole(self):
        self.assertEqual(voice_match.labels([.2, .2, -.05, .2], [2, 2, 1.5, 2]), [True] * 4)
        self.assertEqual(voice_match.labels([.2, .2, -.2, -.2], [2, 2, 2.5, 2.5]), [True, True, False, False])
        self.assertEqual(voice_match.labels([-.2, .2, -.2], [2.5] * 3), [False, True, False])
        self.assertEqual(voice_match.labels([], []), [])

    def test_all_together_once_more_before_he_is_turned_away(self):
        asked = []

        def ear(pieces):
            asked.append(len(pieces))
            return [[.3, .95]] * len(pieces) if len(asked) == 1 else [[.6, .8]]
        got = voice_match.sift(tone(HIM, 6), ear, [[1.0, 0.0]] * 3)
        self.assertEqual((got["whose"], asked), ("mine", [3, 1]))

    def test_the_nearest_samples_count_and_strict_counts(self):
        self.assertEqual(voice_match.alike([1.0, 0.0], [[1.0, 0.0]] * 3 + [[0.0, 1.0]] * 9), 1.0)      # no average over all
        self.assertEqual(voice_match.alike([], [[1.0, 0.0]]), 0.0)
        self.assertLess(voice_match.need(1), voice_match.need(4))
        self.assertLess(voice_match.need(2, 0), voice_match.need(2, 5))
        self.assertLess(voice_match.need(2, 5), voice_match.need(2, 10))

    def test_cutting(self):
        got = voice_match.parts(join(quiet(1), tone(HIM, 7), quiet(.5), tone(HIM, .4), quiet(1)))
        self.assertTrue(all(.9 < (p["to"] - p["from"]) / RATE < 3.6 for p in got), got)
        self.assertAlmostEqual(got[0]["from"] / RATE, 1, delta=.05)
        self.assertEqual(voice_match.parts(array("h")), [])


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(ear_model.stop)
        self.base = Path(tmp.name)
        my_voice._last["at"] = -1000.0
        voice_stay.begin()


class Learning(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(ear_model, "voices", lambda base, pieces: voices([array("h", p) for p in pieces])), mock.patch.object(ear_model, "ready", lambda base: True), mock.patch.object(ear_model, "warm")):
            p.start()
            self.addCleanup(p.stop)

    def teach(self):
        return [my_voice.learn(self.base, my_voice.write(tone(HIM, 5)), w) for w in ("normal", "quiet")]

    def test_learn_and_forget(self):
        with self.assertRaisesRegex(ValueError, "Too little"):
            my_voice.learn(self.base, my_voice.write(tone(HIM, 1)), "normal")
        for bad in (("self",), ("x",)):
            self.assertRaises(ValueError, my_voice.learn, self.base, my_voice.write(tone(HIM, 5)), *bad)
        self.assertFalse(any(x["odd"] for x in self.teach()))
        self.assertTrue(my_voice.learn(self.base, my_voice.write(tone(TV, 5)), "more")["odd"])
        self.assertTrue(my_voice.view(self.base)["taught"])
        my_voice.forget(self.base, "more")
        self.assertEqual({s["way"] for s in my_voice.samples(self.base)}, {"normal", "quiet"})
        my_voice.forget(self.base, "all")
        self.assertEqual(my_voice.samples(self.base), [])

    def test_locked_where_windows_can(self):
        with mock.patch.object(my_voice.secret_box, "seal", lambda t: "dpapi:" + t[::-1]), mock.patch.object(my_voice.secret_box, "open_", lambda t: t[6:][::-1]):
            self.teach()
            self.assertTrue(str(my_voice.store(self.base).load()["samples"]).startswith("dpapi:"))
            self.assertGreater(len(my_voice.samples(self.base)), 2)
        self.assertEqual(my_voice.samples(self.base), [])      # another PC: it does not know him, and does not fall over

    def test_what_goes_on(self):
        go = lambda pcm, short="after", own=False: my_voice.sift(self.base, my_voice.write(pcm), 5, short, own)      # noqa: E731
        self.assertEqual(go(tone(TV, 4))["left"], [])                       # not taught: everything goes on
        self.teach()
        self.assertIsNone(go(tone(TV, 4))["sound"])
        self.assertEqual(go(tone(TV, 4))["left"], [[0, 4.0]])
        short = tone(828, .8)                                               # about .33 alike: nobody can say
        self.assertTrue(go(short)["unsure"])
        self.assertFalse(go(short, "all")["unsure"])
        mixed = go(join(tone(HIM, 3), quiet(.5), tone(TV, 4)))              # and he was here a moment ago
        self.assertAlmostEqual(len(my_voice.read(mixed["sound"])) / RATE, 3.45, delta=.15)
        self.assertEqual(len(mixed["left"]), 1)
        self.assertFalse(go(short)["unsure"])
        self.assertTrue(go(short, "wake")["unsure"])
        self.assertTrue(go(tone(TV, .8))["unsure"])                         # surely not him, but the wake words may be in it

    def test_it_learns_by_itself_only_when_told(self):
        self.teach()
        near = tone(750, 5)
        with mock.patch.object(voice_match, "need", lambda s, strict=5: .1):
            my_voice.sift(self.base, my_voice.write(near), 5, "after")
            self.assertFalse([s for s in my_voice.samples(self.base) if s["way"] == "self"])
            for _ in range(my_voice.SELF + 2):
                my_voice.sift(self.base, my_voice.write(near), 5, "after", True)
        self.assertLessEqual(len([s for s in my_voice.samples(self.base) if s["way"] == "self"]), my_voice.SELF)
        self.assertTrue([s for s in my_voice.samples(self.base) if s["way"] == "self"])

    def ask(self, pcm, said, set_=None, **body):
        store = JsonStore(self.base / "settings.json")
        store.save({"agent": {"mine.who": "mine", **(set_ or {})}})
        heard = []

        def hear(base, sound, *a):
            heard.append(len(my_voice.read(sound)) / RATE)
            return said
        with mock.patch.object(voice, "hear", hear):
            return api_voice.hear(SimpleNamespace(base=self.base, settings=store), {"body": {"sound": base64.b64encode(my_voice.write(pcm)).decode(), "box": "Hi.", **body}}), heard

    def test_the_chat(self):
        self.teach()
        self.assertEqual(options.default("mine.who"), "start")
        got, heard = self.ask(tone(TV, 4), "buy now")
        self.assertEqual((got["box"], got["left"], heard), ("Hi.", [[0, 4.0]], []))      # not even written down
        got, heard = self.ask(tone(TV, 4), "buy now", all=True)
        self.assertIn("buy now", got["box"])
        self.assertEqual(len(heard), 1)
        self.assertIn("buy now", self.ask(tone(TV, 4), "buy now", {"mine.who": "all"})[0]["box"])
        got, _ = self.ask(tone(TV, .8), "Allow it.")
        self.assertEqual((got["do"], got["short"], got["left"]), ("", "Allow it.", [[0, 0]]))
        self.assertEqual(self.ask(tone(TV, .8), "Hey agent, allow it.")[0]["do"], "allow")
        self.assertEqual(self.ask(tone(TV, .8), "Stop.", spoken="and then we go on")[0]["raw"], "Stop.")
        self.assertEqual(self.ask(tone(TV, 4), "x", asleep=True)[0]["do"], "asleep")
        with mock.patch.object(ear_model, "voices", side_effect=ValueError("it stopped")):
            got, _ = self.ask(tone(TV, 4), "buy now")
        self.assertEqual(got["said"], "it stopped")                         # it breaks: nothing is lost, and he is told
        self.assertIn("buy now", got["box"])


    # ---------- stay with the one who starts ----------
    def talk(self, pcm, said="something", **body):
        got, heard = self.ask(pcm, said, {"mine.who": "start"}, **{"talk": "t1", **body})
        return got["box"] != "Hi." or bool(heard and got["do"]), got, heard

    def test_it_stays_with_the_one_who_starts(self):
        self.assertTrue(self.talk(tone(HIM, 3))[0])                         # nothing was taught
        self.assertFalse(self.talk(tone(TV, 4))[0])
        self.assertEqual(self.talk(tone(TV, 4))[2], [])                     # not even written down
        self.assertTrue(self.talk(tone(HIM, 2))[0])
        _, got, heard = self.talk(join(tone(HIM, 3), quiet(.5), tone(TV, 4)))
        self.assertTrue(got["left"] and heard[0] < 4)
        self.assertTrue(self.talk(tone(TV, 4), talk="t2")[0])               # another conversation: somebody else may start it
        self.assertFalse(self.talk(tone(HIM, 4), talk="t2")[0])

    def test_the_first_sentence_with_the_television_behind_it(self):
        _, got, heard = self.talk(join(tone(HIM, 3), quiet(.5), tone(TV, 4)))
        self.assertTrue(got["left"] and heard[0] < 4)

    def test_a_short_first_word_decides_nothing(self):
        self.assertTrue(self.talk(tone(TV, .6), "Hello")[0])
        self.assertTrue(self.talk(tone(HIM, 3))[0])
        self.assertFalse(self.talk(tone(TV, 3))[0])

    def test_a_long_silence_and_back(self):
        self.talk(tone(HIM, 3))
        voice_stay._now["at"] -= 1000
        self.assertTrue(self.talk(tone(TV, 3))[0])                          # he is silent for long: the other one takes over
        self.assertTrue(self.talk(tone(TV, 3))[0])
        self.assertTrue(self.talk(tone(HIM, 3))[0])                         # he speaks again and has it back at once
        self.assertFalse(self.talk(tone(TV, 3))[0])

    def test_he_says_it_was_me(self):
        self.talk(tone(HIM, 3))
        self.assertFalse(self.talk(tone(TV, 3))[0])
        my_voice.me(self.base, my_voice.write(tone(TV, 3)), False)
        self.assertTrue(self.talk(tone(TV, 3))[0])
        self.assertEqual(my_voice.samples(self.base), [])

    def test_who_wakes_it_is_the_one(self):
        self.talk(tone(HIM, 3))
        self.assertEqual(self.talk(tone(TV, 3), "Buy this now", asleep=True)[1]["do"], "asleep")
        self.talk(tone(TV, 3), "Hey agent, good morning", asleep=True)
        self.assertTrue(self.talk(tone(TV, 3))[0])
        self.assertFalse(self.talk(tone(HIM, 3))[0])

    def test_the_microphone_button_each_time_anew(self):
        self.talk(tone(HIM, 3))
        self.assertTrue(self.talk(tone(TV, 3), mic=True)[0])

    def test_dictating_anywhere_leaves_the_others_out(self):
        typed = []
        with mock.patch.object(dictate, "desk"), mock.patch.object(dictate, "watch"), mock.patch.object(dictate, "before", lambda: ("", "")), mock.patch.object(dictate, "put", lambda d, was, box, *a, **k: typed.append(box) or ""):
            self.talk(tone(HIM, 3), "Dear Claude", cursor=True)
            self.talk(tone(TV, 3), "Buy this now", cursor=True)
        self.assertEqual(typed, ["Dear Claude"])


class Model(Base):
    def test_get_run_break_remove(self):
        data = b"onnx" * 50
        with mock.patch.dict(ear_model.MODEL, {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}):
            (lib := say.home(self.base) / "program/x/lib/sherpa-onnx-c-api.dll").parent.mkdir(parents=True)
            lib.write_text("x")
            self.assertFalse(ear_model.ready(self.base))
            with self.assertRaises(ValueError):
                ear_model.voices(self.base, [b"x"])
            with self.assertRaises(ValueError):
                ear_model.install(self.base, get=lambda url, headers=None: io.BytesIO(b"wrong" * 40))
            self.assertFalse(ear_model.ready(self.base))
            ear_model.install(self.base, get=lambda url, headers=None: io.BytesIO(data))
        self.assertTrue(ear_model.ready(self.base))
        (self.base / "ear.py").write_text(PRETEND)
        with mock.patch.object(ear_model, "__file__", str(self.base / "ear_model.py")):
            self.assertEqual(ear_model.voices(self.base, [b"ab", b""]), [[1.0, 4.0], [1.0, 0.0]])
            first = ear_model._now["process"]
            self.assertEqual(ear_model.voices(self.base, []), [])
            self.assertIs(ear_model._now["process"], first)
            with self.assertRaisesRegex(ValueError, "bad"):
                ear_model.voices(self.base, [b""])
            self.assertIsNotNone(first.poll())
            self.assertEqual(len(ear_model.voices(self.base, [b"a"])), 1)       # and it begins anew
        ear_model.remove(self.base)
        self.assertFalse(ear_model.ready(self.base))
        self.assertTrue(json.dumps(my_voice.view(self.base)))


if __name__ == "__main__":
    unittest.main()
