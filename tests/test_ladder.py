"""core/ladder.py: tools, then the browser, then like a person; and what worked on a website is remembered."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import browse, hands, ladder, manner, options
from core.policy import NotRun


class Ladder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "config").mkdir()
        self.set = {"browser.on": True}
        usual = options.Options({})
        self.access = NS(base=self.base, chat_id="l", modes={"web": "allow", "input": "ask"}, opt=lambda k: self.set.get(k, usual(k)))
        for d in (ladder._told, ladder._trouble):
            d.clear()
        self.page = "https://shop.example.com/a"
        browse._tabs[browse._key(self.access)] = NS(url=lambda: self.page, run=lambda op, *a: True, picture=lambda: b"jpg", described=1)
        self.addCleanup(browse._tabs.clear)

    def after(self, name, said, failed, **args):
        return ladder.after(self.access, name, args, said, failed)

    def test_the_next_way_is_named(self):
        self.assertIn("op open with https://shop.example.com/a", self.after("web_fetch", "HTTP 403", True, url=self.page))
        self.assertEqual(self.after("web_fetch", "HTTP 403", True, url=self.page), "")      # said once, not at every try
        self.assertIn("computer", self.after("browser", "It is grey.", True, op="click"))
        self.assertIn("op look", self.after("run_command", "failed", True, command="curl http://localhost:3000/"))
        self.assertEqual(self.after("run_command", "failed", True, command="npm run build"), "")
        self.assertEqual(self.after("web_fetch", "A fine page. " * 200, False, url="https://a.example.org"), "")

    def test_only_as_far_as_he_set_it(self):
        self.set["web.ladder"] = "stop"
        self.assertEqual(self.after("web_fetch", "HTTP 403", True, url=self.page), "")
        self.set["web.ladder"] = "browser"
        self.assertTrue(self.after("web_fetch", "HTTP 403", True, url=self.page))
        self.assertEqual(self.after("browser", "It is grey.", True, op="click"), "")
        self.set["browser.on"] = False
        self.assertEqual(self.after("web_fetch", "HTTP 403", True, url="https://b.example.com"), "")

    def test_what_worked_is_remembered(self):
        self.after("web_fetch", "HTTP 403", True, url=self.page)
        self.after("browser", "text " * 300, False, op="open")
        self.assertEqual(ladder.way_of(self.base, "shop.example.com")["way"], "browser")
        self.assertIn("Not tried", ladder.before(self.access, "web_fetch", {"url": self.page}))
        self.assertEqual(ladder.before(self.access, "web_fetch", {"url": "https://other.example.org"}), "")
        self.after("browser", "It is grey.", True, op="click")
        self.after("computer", "Click on Button.", False, op="click")
        self.assertEqual(ladder.way_of(self.base, "shop.example.com")["way"], "human")
        self.assertEqual(manner.here(self.access, host="shop.example.com", browser=True).way, "human")
        with mock.patch.object(time, "time", return_value=time.time() + 40 * 86400):      # a month later: looked at anew
            self.assertEqual(ladder.way_of(self.base, "shop.example.com"), {})

    def test_nothing_is_learned_without_a_failure(self):
        self.after("browser", "text " * 300, False, op="open")
        self.after("computer", "Click.", False, op="click")
        self.assertEqual(ladder.known(self.base), {})

    def test_his_word_stands(self):
        ladder.put(self.base, "https://shop.example.com/x", "tools", "", True)
        self.after("web_fetch", "HTTP 403", True, url=self.page)
        self.after("browser", "text " * 300, False, op="open")
        self.assertEqual(ladder.way_of(self.base, "shop.example.com")["way"], "tools")
        ladder.put(self.base, "shop.example.com", "", "", True)
        self.assertEqual(ladder.known(self.base), {})

    def test_look_shows_what_he_sees(self):
        tab = browse._tabs[browse._key(self.access)]
        with mock.patch.object(browse, "here", lambda a, t: "x"), mock.patch.object(hands, "look_at", lambda p, q, k, w: {"answer": f"A shop with {k}."}):
            self.assertIn("A shop with jpeg.", browse._seen(self.access, tab, "What is there?"))
            tab.run = lambda op, *a: False            # a password stands there to be read
            with self.assertRaises(NotRun):
                browse._seen(self.access, tab)


if __name__ == "__main__":
    unittest.main()
