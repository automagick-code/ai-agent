"""On Never, and he asks for it himself (core/once.py): the box comes, only then, and only for this step."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import guard, manner, once, options, permissions, runner, site_groups, site_lists, undo
from core.policy import NotRun
from core.store import JsonStore


class Box(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "app"
        self.base.mkdir()
        self.said = []

    def runner(self, asked=True, perms=None, **opt):
        settings = JsonStore(self.base / "config" / "settings.json", {})
        settings.save({"agent": {"answers.smart": True, **{k.replace("__", "."): v for k, v in opt.items()}}, "permissions": perms or {}, "folders": [str(self.base)]})
        access = permissions.Access(SimpleNamespace(base=self.base, settings=settings), "c1")
        p = mock.patch.object(guard, "decide", lambda *a, **k: (self.said.append(a[1]) or asked, "", ""))
        p.start()
        self.addCleanup(p.stop)
        return runner.Runner(self.base, access, undo.Changes(self.base, "c1"), said=lambda: ["x"]), access

    def test_a_command_he_orders_himself(self):
        r, access = self.runner(do__install="no")
        got = r.gate("run_command", {"command": "winget install VideoLAN.VLC"})
        self.assertTrue(got["summary"].startswith(once.SAY), got["summary"])
        self.assertNotIn("guard", got)                 # his words bring the box, they do not press it
        once.begin(access)
        self.assertEqual((access.opt("do.install"), type(access.opt)), ("no", options.Options))      # nothing stays

    def test_the_model_can_not_bring_it_up(self):
        r, _a = self.runner(asked=False, do__install="no")
        with self.assertRaisesRegex(NotRun, "switched this off"):
            r.gate("run_command", {"command": "winget install VideoLAN.VLC"})

    def test_it_can_be_switched_off(self):
        for more in ({"answers__never": "no"}, {"answers__smart": False}):
            r, _a = self.runner(do__install="no", **more)
            with self.assertRaises(NotRun):
                r.gate("run_command", {"command": "winget install VideoLAN.VLC"})
        self.assertEqual(self.said, [])

    def test_what_the_app_forbids_stays(self):
        r, _a = self.runner()
        with self.assertRaises(NotRun):
            r.gate("run_command", {"command": "type config\\browser_line.json"})
        self.assertEqual(self.said, [])

    def test_mouse_and_keyboard_until_the_reply_is_over(self):
        r, access = self.runner(perms={"input": "off"})
        got = r.gate("computer", {"op": "windows"})
        self.assertTrue(got["summary"].startswith(once.SAY))
        once.did(access, "computer")
        access.hands = True
        self.assertIsNone(r.gate("computer", {"op": "windows"}))
        self.assertEqual(len(self.said), 1)
        self.assertTrue(once.words(access, "hands") and not once.words(access, "any"))

    def test_mouse_and_typing_for_a_kind_of_website(self):
        with mock.patch.object(site_lists, "look", lambda b, h: mock.Mock(ranked=True, good=[], rank=0)):
            self.assertEqual(site_groups.of(self.base, "tiny.org"), "unknown")
            manner.change(self.base, manner.place("browser"), {"type": "quick", "way": "any"})
            manner.change(self.base, manner.place("kind", "unknown"), {"type": "person", "put": "paste"})
            self.assertEqual(manner.of(self.base, "", "tiny.org", True), {"type": "person", "way": "any", "put": "paste"})
            manner.change(self.base, manner.place("site", "tiny.org"), {"type": "even"})
            self.assertEqual(manner.of(self.base, "", "tiny.org", True)["type"], "even")
        with self.assertRaises(ValueError):
            manner.place("kind", "nonsense")


if __name__ == "__main__":
    unittest.main()
