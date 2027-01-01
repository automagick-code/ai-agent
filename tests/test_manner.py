"""core/manner.py: like a person, for one program, his browser or one website; what is not set follows the wider one."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import bridge, hands, his_tab, manner, options, typist
from tests.test_hands import Fake
from web import api_browser


class Each(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "config").mkdir()
        self.access = NS(base=self.base, chat_id="m", opt=options.Options({}), project=None)
        self.addCleanup(hands._way.clear)

    def test_website_before_browser_before_everywhere(self):
        manner.change(self.base, "browser", {"way": "hands", "speed": 5})
        manner.change(self.base, manner.place("site", "https://shop.example.com/x"), manner.PERSON)
        shop, other = manner.here(self.access, host="www.shop.example.com", browser=True), manner.here(self.access, host="example.org", browser=True)
        self.assertEqual((shop.way, shop("type"), shop("speed")), ("human", "person", 5))
        self.assertEqual((other.way, other("type"), other("speed")), ("hands", "quick", 5))
        self.assertEqual(manner.here(self.access, program="notepad.exe").way, "any")
        hands._way["m"] = "human"                     # said in the chat: counts before all
        self.assertEqual(manner.here(self.access, host="example.org", browser=True)("type"), "person")
        with self.assertRaises(ValueError):
            manner.change(self.base, "browser", {"way": "funny"})
        with self.assertRaises(ValueError):
            manner.change(self.base, "browser", {"speed": 100000})
        manner.change(self.base, "browser", None)
        self.assertNotIn("browser", manner.load(self.base))

    def test_one_program_gets_a_person_the_other_does_not(self):
        manner.change(self.base, manner.place("program", r"C:\x\Notepad.exe"), {**manner.PERSON, "speed": 10})
        d, filled, rests = Fake(), [], []
        d.program = lambda i: self.name
        d.act = lambda w, c, text=None: filled.append(text) or True
        with mock.patch.object(hands.his_hands, "of", lambda *a: None):
            for self.name, straight in (("other.exe", True), ("notepad.exe", False)):
                filled.clear(), rests.clear(), d.log.clear()
                h = hands.Hands(d, "m", sleep=rests.append, way="any", access=self.access, quiet=0)
                h.do({"op": "type", "window": "notes", "on": "name", "text": "Hello there."})
                self.assertEqual(bool(filled), straight, self.name)
        self.assertEqual("".join(x for x in d.log if isinstance(x, str)), "Hello there.")
        self.assertGreater(len({round(r, 4) for r in rests}), 10)      # uneven

    def test_his_key_follows_the_program(self):
        opt = self.access.opt
        self.assertEqual(typist.usual(opt, {}), (1 / opt("input.speed"), "human", "shift"))
        self.assertEqual(typist.usual(opt, {"type": "person", "speed": 4, "enter": "shift"}), (.25, "human", "shift"))
        self.assertEqual(typist.usual(opt, {"type": "range", "least": 50, "most": 90})[1], "50-90")

    def test_the_old_list_comes_along(self):
        (self.base / "config" / "program_letters.json").write_text(json.dumps(["putty"]))
        self.assertEqual(manner.letters(self.base), ["putty"])
        self.assertFalse((self.base / "config" / "program_letters.json").exists())
        self.assertEqual(manner.of(self.base, "PuTTY.exe"), {"type": "even"})

    def test_the_page_can_set_it(self):
        app = NS(base=self.base, settings=NS(load=lambda: {}), get_scan=lambda: {"models": []})
        got = api_browser.programs_post(app, {"body": {"name": "notepad", "put": manner.PERSON}})
        self.assertEqual(got["rules"], [{"name": "notepad", "what": "", "own": manner.PERSON}])
        self.assertEqual(api_browser.programs_post(app, {"body": {"name": "notepad", "drop": True}})["rules"], [])
        self.assertEqual(api_browser.post(app, {"body": {"manner": {"kind": "site", "name": "example.com", "put": {"way": "human"}}}})["manner"], {"site example.com": {"way": "human"}})

    def test_in_the_tab(self):
        manner.change(self.base, "browser", manner.PERSON)
        m, sent = manner.here(self.access, host="example.org", browser=True), []
        text = "A longer text, " * 20

        def call(do, timeout=30, **a):
            sent.append((do, a))
            return {"how": "ok", "x": 400, "y": 300, "w": 120, "h": 30} if a.get("op") == "aim" else ["ok", "it", "name"] if a.get("op") == "typed" else {"how": "ok"} if do == "click" else "ok"
        tab = his_tab.Tab(lambda: [], 5)
        with mock.patch.object(bridge, "call", call):
            tab.click(1, "k", False, m)
            hand = sent[-1][1]["hand"]
            self.assertGreater(len(hand["way"]), 4)
            self.assertLess(abs(hand["dx"]), 60)
            self.assertLess(abs(hand["dy"]), 15)
            sent.clear()
            self.assertEqual(tab.fill(1, text, m.rests(text)), "it")
            typed = [a for do, a in sent if do == "type"]
            self.assertEqual("".join(a["text"] for a in typed), text)
            self.assertEqual([a["first"] for a in typed].count(True), 1)
            self.assertEqual([a["last"] for a in typed].index(True), len(typed) - 1)
            sent.clear()
            tab.click(1, "k", False, manner.Manner({}, self.access.opt))      # the fastest: nothing of that
            self.assertNotIn("hand", sent[-1][1])
        self.assertLessEqual(sum(m.rests("x" * 20000)), manner.LONGEST * 1100)


if __name__ == "__main__":
    unittest.main()
