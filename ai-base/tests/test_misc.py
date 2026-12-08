import json
import tempfile
import unittest
from pathlib import Path

from core.store import JsonStore
from core.watchdog import Presence


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.path = Path(self.tmp.name) / "sub" / "s.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults_update_and_roundtrip(self):
        s = JsonStore(self.path, {"a": 1, "b": 2})
        self.assertEqual(s.load(), {"a": 1, "b": 2})
        s.update(b=5, c=9)
        self.assertEqual(JsonStore(self.path, {"a": 1}).load(), {"a": 1, "b": 5, "c": 9})

    def test_corrupt_file_is_set_aside(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{not json")
        self.assertEqual(JsonStore(self.path, {"a": 1}).load(), {"a": 1})
        self.assertTrue(self.path.with_suffix(".bad").exists())

    def test_non_dict_json_ignored(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps([1, 2]))
        self.assertEqual(JsonStore(self.path, {"a": 1}).load(), {"a": 1})


class PresenceTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.p = Presence(clock=lambda: self.now, first_wait=60, silent_limit=100, close_grace=6)

    def test_waits_for_first_window_then_gives_up(self):
        self.now = 59
        self.assertFalse(self.p.expired())
        self.now = 61
        self.assertTrue(self.p.expired())

    def test_close_without_return_expires_after_grace(self):
        self.p.ping()
        self.p.closed()
        self.now = 5
        self.assertFalse(self.p.expired())
        self.now = 7
        self.assertTrue(self.p.expired())

    def test_reload_does_not_expire(self):
        self.p.ping()
        self.p.closed()
        self.now = 2
        self.p.ping()  # new page loaded
        self.now = 50
        self.assertFalse(self.p.expired())

    def test_long_silence_expires(self):
        self.p.ping()
        self.now = 101
        self.assertTrue(self.p.expired())


if __name__ == "__main__":
    unittest.main()
