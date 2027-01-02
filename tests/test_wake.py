"""core/wake.py: his browser is closed and a job needs it: it is opened once, minimized, and only his."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import bridge, options, wake


class Wake(unittest.TestCase):
    def setUp(self):
        self.base, self.there, self.started = Path(tempfile.mkdtemp()), False, []
        self.profiles = self.base / "User Data"
        self.profiles.mkdir()
        self.set = {"browser.on": True}
        self.access = NS(base=self.base, opt=lambda id_: options.Options({"agent": self.set})(id_))
        p = lambda *a: self.enterContext(mock.patch.object(*a))      # noqa: E731
        p(bridge, "there", lambda: self.there)
        p(wake.ext_lock, "secret", lambda base: "s")
        p(wake, "_program", lambda base: ("brave.exe", self.profiles))
        p(wake, "WAIT", .5)
        p(wake, "_last", {"at": -1e9})

        def start(program):
            self.started.append(program)
            self.there = True
        p(wake, "_start", start)

    def test_it_is_opened_once(self):
        self.assertEqual(wake.up(self.access), "")
        self.assertEqual(wake.up(self.access), "")
        self.there = False                            # he closed it again
        self.assertIn("stays closed", wake.up(self.access))
        self.assertEqual(self.started, ["brave.exe"])

    def test_a_running_one_is_left_alone(self):
        (self.profiles / "lockfile").write_text("")
        self.assertIn("does not answer", wake.up(self.access))
        self.assertEqual(self.started, [])

    def test_switched_off_or_the_workshop(self):
        self.set["browser.wake"] = False
        self.assertIn("switched off", wake.up(self.access))
        self.set = {"browser.on": True}
        with mock.patch.object(wake.which_copy, "workshop", lambda b: True):
            self.assertEqual(wake.up(self.access), "his browser is closed")
        self.assertEqual(self.started, [])

    def test_it_does_not_answer(self):
        with mock.patch.object(wake, "_start", lambda p: None):
            self.assertIn("in time", wake.up(self.access))

    def test_which_one(self):
        wake.remember(self.base, "Microsoft Edge")
        wake.remember(self.base, "")
        self.assertEqual(wake._store(self.base).load()["kind"], "edge")
        wake.remember(self.base, "Brave")
        self.assertEqual(wake._store(self.base).load()["kind"], "brave")

    def test_never_from_an_empty_folder(self):        # the tests themselves must not open his browser
        with mock.patch.object(wake.ext_lock, "secret", lambda b: ""):
            self.assertEqual(wake.why_not(self.access), "his browser is closed")


if __name__ == "__main__":
    unittest.main()
