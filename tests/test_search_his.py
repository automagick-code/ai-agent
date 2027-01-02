"""Searching in the browser he uses (core/search_chain.py, place "Your browser"): after the free services, before the hidden one; a check for humans ends it there."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import agent_web, bridge, headless, options, reading, search_chain, search_sources as src, ways

PAGE = '<html><body><div class="snippet"><a href="https://good.test/cards">Cheap cards and where to get them</a><p>A long list.</p></div></body></html>'


class His(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        (self.base / "config").mkdir()
        self.opened, self.answer = [], PAGE
        self.access = NS(base=self.base, chat_id="s", opt=options.Options({"agent": {"browser.on": True}}))
        p = lambda *a: self.enterContext(mock.patch.object(*a))      # noqa: E731
        p(agent_web, "home", self.base)
        p(bridge, "state", lambda b: "closed")
        p(headless, "find", lambda: "brave.exe")
        p(search_chain, "FREE", ("Exa",))
        p(search_chain, "_memory", {"rest": {}, "last": {}, "cache": {}, "pace": {}})
        p(search_chain.time, "sleep", lambda s: None)

        def no(*a):
            raise ValueError("down")
        p(src, "exa", no)
        p(src, "hidden_browser", lambda *a: lambda q, k="": self.opened.append("hidden") or [{"url": "https://hidden.test", "title": "Hidden", "text": ""}])

        def source(access, url):
            self.opened.append(url)
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        p(reading, "source", source)

    def names(self):
        return [p["name"] for p in search_chain.places(self.access.opt)]

    def test_before_the_hidden_one(self):
        self.assertEqual(self.names()[:3], ["Exa", "Your browser", "Browser search"])
        said = search_chain.search("cheap cards", self.access.opt, self.access)
        self.assertIn("found with Your browser", said)
        self.assertIn("https://good.test/cards", said)
        self.assertEqual(self.opened, ["https://search.brave.com/search?source=web&q=cheap+cards"])

    def test_a_check_for_humans_ends_it_there(self):
        self.answer = reading.Wall("x")
        self.assertIn("Browser search", search_chain.search("cheap cards", self.access.opt, self.access))
        self.assertGreater(search_chain._load()["rest"]["Your browser"]["until"], time.time() + 300)

    def test_not_there(self):
        self.access.opt = options.Options({})
        self.assertNotIn("Your browser", self.names())
        self.access.opt = options.Options({"agent": {"browser.on": True}})
        with mock.patch.object(bridge, "state", lambda b: "new"):
            self.assertNotIn("Your browser", self.names())

    def test_an_order_of_before_and_his_words_for_one_job(self):
        search_chain.change({"order": ["Bing", "Browser search", "Exa"]})
        self.assertEqual(self.names()[:4], ["Bing", "Your browser", "Browser search", "Exa"])
        self.access.ways_said = ways.said(self.base, "Ways for searching: browser")
        self.assertIn("Your browser", search_chain.search("cheap cards", self.access.opt, self.access))

    def test_what_stood_on_the_page_ways_moves_over_once(self):
        file = self.base / "config" / "ways.json"
        file.write_text(json.dumps({"all": {"search": [{"way": "browser", "on": True}, {"way": "tools", "on": True}], "read": [{"way": "tools", "on": True}]}, "project 3": {"search": [{"way": "tools", "on": True}]}}))
        self.assertTrue(ways.move_search(self.base))
        self.assertEqual(self.names()[0], "Your browser")
        self.assertEqual({k: list(v) for k, v in ways.load(self.base).items()}, {"all": ["read"]})
        self.assertFalse(ways.move_search(self.base))


if __name__ == "__main__":
    unittest.main()
