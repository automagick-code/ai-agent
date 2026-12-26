"""The numbers in the bar at the top."""
import unittest
from unittest import mock

from core import hardware


class Hardware(unittest.TestCase):
    def test_it_reads(self):
        hardware._last.update(at=-1e9, now={}, cpu=None)
        got = hardware.read(lambda: {"used": 7.1, "total": 12, "load": 30})
        self.assertEqual(got["gpu"]["total"], 12)
        self.assertGreater(got["ram"]["total"], 0)
        self.assertIsNone(got["cpu"])                  # it needs two looks
        self.assertIs(hardware.read(lambda: 1 / 0), got)      # fresh enough: nobody is asked again
        hardware._last["at"] = -1e9
        with mock.patch.object(hardware, "_cpu_times", lambda: (hardware._last["cpu"][0] + 25, hardware._last["cpu"][1] + 100)):
            got = hardware.read(lambda: 1 / 0)
        self.assertEqual((got["gpu"], got["cpu"]), (None, 25))
