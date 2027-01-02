"""12-27 07:18: typing the clipboard, a search place with a job flow of its own, the browser in a window, the closed box's two buttons."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_web, appdb, box, flows, headless, options, search_chain, search_sources, typist


class Desk:
    def __init__(self, stop_after=999, leave_after=999):
        self.out, self.stop, self.leave = [], stop_after, leave_after

    def active(self):
        return 1 if len(self.out) < self.leave else 2

    def escape(self):
        return len(self.out) >= self.stop

    def char(self, c):
        self.out.append(c)

    def key(self, code, down):
        if down:
            self.out.append({13: "\n", 9: "\t"}[code])


class Typing(unittest.TestCase):
    def test_keys(self):
        self.assertEqual((typist.parse("ctrl+alt+v"), typist.parse("Win + F5")), ((3, 86), (8, 116)))
        for bad in ("v", "ctrl", "shift+a", "ctrl+vv", "ctrl+a+b", "", "ctrl+f13"):
            with self.assertRaises(ValueError):
                typist.parse(bad)

    def test_letter_by_letter_until_stopped(self):
        text, no = "a\r\nb\tü€", lambda s: None
        desk = Desk()
        self.assertEqual((typist.write(desk, text, 0, sleep=no), "".join(desk.out)), (6, "a\nb\tü€"))
        self.assertEqual((typist.write(Desk(stop_after=2), text, 0, sleep=no), typist.write(Desk(leave_after=3), text, 0, sleep=no)), (2, 3))
        held = iter([True, True, False])
        self.assertEqual(typist.write(Desk(), "x", 0, lambda: next(held), no), 1)

    def test_off_and_in_the_workshop_nothing_listens(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = SimpleNamespace(base=Path(tmp), settings=SimpleNamespace(load=lambda: {"agent": {}}))
            self.assertEqual((typist.follow(app), typist._state["thread"]), ("", None))
            on = SimpleNamespace(base=Path(tmp), settings=SimpleNamespace(load=lambda: {"agent": {"typist.paste": "all"}}))
            with mock.patch.object(typist.which_copy, "workshop", lambda b: True):
                self.assertEqual(typist.follow(on), "")
            self.assertIn(typist.follow(on), ("Only on Windows.", ""))
            typist.follow(app)


class Places(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, agent_web, "home", agent_web.home)
        self.base = Path(tmp.name)
        appdb.open_db(self.base)
        agent_web.setup(self.base)
        flows.save(self.base, "deep look", "1. Open the first three pages")

    def test_a_place_with_a_flow(self):
        rows = [{"url": "https://a.example/x", "title": "A", "text": "t"}]
        with mock.patch.object(search_chain, "_sources", lambda opt, access=None: search_chain._his([("Exa", lambda q, k: rows, "", 0)])):
            search_chain.change({"set": {"name": "Exa", "flow": "deep look", "gap": 5}})
            self.assertIn("first three pages", search_chain.search("red shoes"))
            self.assertIn("first three pages", search_chain.search("red shoes"))      # also when it comes from what was kept
            search_chain.change({"set": {"name": "Exa"}})
            self.assertNotIn("first three", search_chain.search("red shoes"))
            search_chain.change({"add": {"name": "My way", "url": "", "flow": "deep look"}})
            said = search_chain.search("blue shoes")
            self.assertTrue("Nothing was searched yet" in said and "blue shoes" in said and "first three" in said)
            self.assertIn("a.example", search_chain.search("blue shoes"))             # asked again on the way: the next place answers
            with self.assertRaises(ValueError):
                search_chain.change({"set": {"name": "My way", "flow": ""}})
        with self.assertRaises(ValueError):
            search_chain.change({"add": {"name": "Nothing", "url": "", "flow": ""}})
        search_chain.change({"usual": True})
        self.assertIn("My way", [p["name"] for p in search_chain.places()])

    def test_the_browser_in_a_window_and_the_old_name(self):
        search_chain._file("search_sources.json").parent.mkdir(exist_ok=True)
        search_chain._file("search_sources.json").write_text(json.dumps({"order": ["Brave Search in a hidden Brave", "Exa"], "off": []}))
        with mock.patch.object(headless, "find", lambda: "brave.exe"), mock.patch.object(headless, "seen", return_value="x") as window, mock.patch.object(headless, "page", return_value="x") as hidden, mock.patch.object(search_sources, "read_page", return_value=[]):
            self.assertEqual(search_chain.places()[0]["name"], search_chain.BROWSER)
            search_chain._sources(None)[0][1]("a", "")
            search_chain.change({"set": {"name": search_chain.BROWSER, "visible": True}})
            search_chain._sources(None)[0][1]("a", "")
        self.assertEqual((hidden.call_count, window.call_count), (1, 1))


class Box(unittest.TestCase):
    def test_getting_the_image(self):
        did, opt = [], options.Options({})
        with mock.patch.object(box, "ready", lambda o, **k: {"linux": "x", "windows": "x", "tool": "docker"}):
            box.pull(opt, lambda a, s: did.append(a) or (0, ""))
            time.sleep(.2)
            self.assertEqual(did, [["docker", "pull", "python:3.12-slim"]])
            with self.assertRaises(ValueError):
                box.pull(options.Options({"agent": {"box.image": "--privileged x"}}))
        with mock.patch.object(box, "ready", lambda o, **k: {"linux": "x", "windows": "x", "tool": ""}), self.assertRaises(ValueError):
            box.pull(opt)
