"""The quiet sound that keeps the headphones awake (core/stay_awake.py, 01-01 00:40)."""
import array
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import options, quiet, stay_awake
from web import api, api_awake  # noqa: F401


class Awake(unittest.TestCase):
    def setUp(self):
        self.base, self.played, self.still, self.there = Path(tempfile.mkdtemp()), [], 0, True
        self.set = {"stay.on": True}
        usual = options.Options({})
        self.opt = lambda k: self.set.get(k, usual(k))
        stay_awake._now.update(plays=False, at=0.0, level=0, why="off", loud=0.0)
        self.enterContext(mock.patch.object(stay_awake, "_play", lambda p: self.played.append(p and p.name) or self.there))
        self.enterContext(mock.patch.object(quiet, "untouched", lambda: self.still))

    def look(self, now):
        stay_awake.look(self.base, self.opt, now)
        return stay_awake.state()

    def test_off_as_it_comes(self):
        self.set = {}
        self.assertEqual((self.look(100), self.played), ("off", []))

    def test_only_while_he_is_there(self):
        self.assertEqual(self.look(100), "plays")
        self.look(130)
        self.assertEqual(len(self.played), 1)         # it still plays
        self.look(161)
        self.assertEqual(len(self.played), 2)         # the next piece begins before the first one ends
        self.still = 15 * 60 + 1
        self.assertEqual((self.look(170), self.played[-1]), ("rests", None))
        self.look(173)
        self.assertEqual(len(self.played), 3)         # silence is said once
        self.still = 0
        self.assertEqual(self.look(176), "plays")
        self.still, self.set["stay.minutes"] = 99999, 0
        self.assertEqual(self.look(300), "plays")     # 0: it never stops

    def test_his_changes_count_at_once(self):
        self.look(100)
        self.set["stay.level"] = 7
        self.look(103)
        self.assertEqual(self.played[-1], "hiss-7-65.wav")
        self.set["stay.on"] = False
        self.assertEqual((self.look(106), self.played[-1]), ("off", None))

    def test_no_sound_output(self):
        self.there = False
        self.assertEqual(self.look(100), "none")
        with self.assertRaises(ValueError):
            api_awake.post(NS(base=self.base), {"body": {"try": True}})
        self.there = True
        self.assertEqual(self.look(103), "plays")     # headphones are back

    def test_the_try_is_not_cut_off(self):
        with mock.patch.object(stay_awake.time, "monotonic", lambda: 200):
            api_awake.post(NS(base=self.base), {"body": {"try": True}})
        self.look(201)
        self.assertEqual(self.played, ["hiss-10-3.wav"])
        self.look(204)
        self.assertEqual(self.played[-1], "hiss-4-65.wav")

    def test_the_hiss(self):
        for level, top in ((1, 1), (4, 8), (10, 512)):
            with wave.open(str(stay_awake.sound(self.base, level, 5))) as w:
                data = array.array("h", w.readframes(w.getnframes()))
                self.assertEqual((max(data), min(data)), (top, -top))      # a sound and not silence, and never louder than this
        with wave.open(str(stay_awake.sound(self.base, 4))) as w:
            self.assertEqual(w.getnframes() / w.getframerate(), 65)


if __name__ == "__main__":
    unittest.main()
