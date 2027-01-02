"""A website and its parts: search.ebay.com and ebay.com/sch below ebay.com (01-01 06:48 and 06:52; site_rules.chain, site_own.of, ladder.found, web/api_browser.py)."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import bridge, browse, ladder, manner, options, site_own, site_rules, site_visits, ways
from web import api, api_browser  # noqa: F401

on = site_rules.host


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        (self.base / "config").mkdir()
        self.set, usual = {"browser.on": True}, options.Options({})
        self.access = NS(base=self.base, chat_id="p", modes={"web": "allow", "input": "ask"}, opt=lambda k: self.set.get(k, usual(k)))
        for d in (ladder._told, ladder._trouble):
            d.clear()
        self.addCleanup(browse._tabs.clear)
        self.enterContext(mock.patch.object(bridge, "state", lambda base: "there"))


class Names(unittest.TestCase):
    def test_areas(self):
        for url, want in (("https://www.ebay.com/sch/i.html?q=1", "sch"), ("https://ebay.com/itm/123456789", "itm"), ("https://x.com/en-us/shop/a", "en-us/shop"), ("https://x.com/", ""), ("https://x.com/rtx-3060-12gb-used", ""),
                          ("https://x.com/p/../admin", ""), ("https://x.com/%2e%2e/a", ""), ("https://x.com/20270101/a", "")):
            self.assertEqual(site_rules.area(on(url)), want, url)
        self.assertEqual(on("https://www.ebay.com/sch"), "www.ebay.com")      # it is still only its name
        self.assertEqual([site_rules.place(x) for x in ("ebay.com/sch", "https://www.ebay.com/sch/i.html?q=2", "search.ebay.com", "ebay.com/b/Graphics")], ["ebay.com/sch", "ebay.com", "search.ebay.com", "ebay.com/b/graphics"])
        self.assertEqual([site_rules.main(x) for x in ("search.ebay.com/x", "ebay.com/sch", "a.b.co.uk", "me.github.io/x")], ["ebay.com", "ebay.com", "b.co.uk", "me.github.io"])

    def test_which_count(self):
        names = ["ebay.com/sch", "ebay.com", "search.ebay.com", "evil-ebay.com", "ebay.com/s"]
        self.assertEqual(site_rules.chain(names, on("https://www.ebay.com/sch/x")), ["ebay.com", "ebay.com/sch"])
        self.assertEqual(site_rules.chain(names, on("https://search.ebay.com/a")), ["ebay.com", "search.ebay.com"])
        self.assertEqual(site_rules.chain(names, on("https://ebay.com/schnell")), ["ebay.com"])


class Settings(Base):
    def test_what_is_not_set_comes_from_the_website(self):
        site_own.change(self.base, "ebay.com", {"cookies": "reject", "post": "never", "note": "English only.", "pay": "limit", "most": 50, "left": 2})
        site_own.change(self.base, "search.ebay.com", {"post": "ask", "note": "Sort by price."})
        got = site_own.of(self.base, on("https://search.ebay.com/a"))
        self.assertEqual((got["cookies"], got["post"], got["note"], got["most"]), ("reject", "ask", "English only.\nSort by price.", 50))
        self.assertEqual(site_own.of(self.base, on("https://ebay.com/a"))["post"], "never")
        site_own.used(self.base, on("https://search.ebay.com/a"), "Pay now")
        self.assertEqual(site_own.load(self.base)["ebay.com"]["left"], 1)      # counted where the limit stands
        site_own.change(self.base, "ebay.com/sch", {"pay": "never"})
        got = site_own.of(self.base, on("https://ebay.com/sch/x"))
        self.assertEqual((got["pay"], got.get("most")), ("never", None))      # an answer of its own: not the limit of the website

    def test_mouse_and_ways_too(self):
        manner.change(self.base, manner.place("site", "ebay.com"), {"way": "human"})
        manner.change(self.base, manner.place("site", "ebay.com/sch"), {"type": "person"})
        got = manner.of(self.base, host=on("https://ebay.com/sch/a"))
        self.assertEqual((got["way"], got["type"]), ("human", "person"))
        ways.change(self.base, ways.place("site", "ebay.com/sch"), "read", [{"way": "browser"}])
        self.assertEqual(ways.rows(self.access, "read", "", on("https://ebay.com/sch/a"))[1], "site ebay.com/sch")
        self.assertEqual(ways.rows(self.access, "read", "", on("https://ebay.com/itm/a"))[1], "")


class Learned(Base):
    def read(self, url, good):
        ladder.after(self.access, "web_fetch", {"url": url}, "text " * 300 if good else "HTTP 403", not good)

    def browser(self, url):
        browse._tabs[browse._key(self.access)] = NS(url=lambda: url)
        ladder.after(self.access, "browser", {"op": "open", "url": url}, "text " * 300, False)

    def test_nothing_is_kept_while_all_works(self):
        for x in ("a", "b", "sch/x", "itm/9"):
            self.read(f"https://ebay.com/{x}", True)
        self.assertEqual(ladder.known(self.base), {})

    def test_a_part_that_needs_another_way(self):
        self.read("https://ebay.com/itm/1", True)
        self.read("https://ebay.com/sch/x", False)
        self.browser("https://ebay.com/sch/x")
        self.assertEqual({k: v["way"] for k, v in ladder.known(self.base).items()}, {"ebay.com/sch": "browser"})
        self.assertEqual(ladder.way_of(self.base, on("https://www.ebay.com/sch/other")).get("way"), "browser")
        self.assertEqual(ladder.way_of(self.base, on("https://ebay.com/itm/2")), {})
        self.assertEqual(ladder.way_of(self.base, on("https://ebay.com/sch/z")).get("way"), "browser")      # core/reading.py begins there
        self.assertEqual(ladder.before(self.access, "web_fetch", {"url": "https://ebay.com/itm/3"}), "")

    def test_the_first_page_speaks_for_the_website(self):
        self.read("https://ebay.com/sch/x", False)
        self.browser("https://ebay.com/sch/x")
        self.assertEqual(list(ladder.known(self.base)), ["ebay.com"])

    def test_one_part_is_not_blamed_for_another(self):
        self.read("https://ebay.com/a", True)
        self.read("https://ebay.com/sch/x", False)
        self.browser("https://ebay.com/itm/x")
        self.assertEqual(ladder.known(self.base), {})

    def test_many_parts_are_the_website(self):
        self.read("https://ebay.com/a", True)
        for x in ("sch", "itm", "b", "deals"):
            self.read(f"https://ebay.com/{x}/x", False)
            self.browser(f"https://ebay.com/{x}/x")
        self.assertEqual({k: v["way"] for k, v in ladder.known(self.base).items()}, {"ebay.com": "browser"})

    def test_what_he_said_stays(self):
        ladder.put(self.base, "ebay.com/sch", "tools", his=True)
        self.read("https://ebay.com/a", True)
        self.read("https://ebay.com/sch/x", False)
        self.browser("https://ebay.com/sch/x")
        self.assertEqual(ladder.known(self.base)["ebay.com/sch"]["way"], "tools")


class Page(Base):
    def post(self, **b):
        return api_browser.post(NS(base=self.base, settings=NS(load=lambda: {})), {"body": b})["rules"]

    def test_one_row_with_its_parts(self):
        self.enterContext(mock.patch.object(api_browser, "_eyes", lambda app: {}))
        site_visits.note(self.base, on("https://www.ebay.com/a"), "opened ebay")
        site_visits.note(self.base, on("https://search.ebay.com/a"), "opened search")
        ladder.put(self.base, "ebay.com/sch", "browser", "x")
        rows = api_browser._sites(self.base)
        self.assertEqual([(r["name"], [p["name"] for p in r["below"]]) for r in rows], [("ebay.com", ["ebay.com/sch", "search.ebay.com"])])
        self.assertEqual((rows[0]["times"], rows[0]["below"][1]["times"], rows[0]["below"][0]["way"]["way"]), (2, 1, "browser"))
        got = self.post(below={"of": "ebay.com", "name": "/deals"})[0]
        self.assertIn("ebay.com/deals", [p["name"] for p in got["below"]])
        for bad in ("amazon.com", "ebay.com", "evil-ebay.com/x", ""):
            with self.assertRaises(ValueError):
                self.post(below={"of": "ebay.com", "name": bad})
        self.assertIn("ebay.com/b", [p["name"] for p in self.post(below={"of": "ebay.com", "name": "https://www.ebay.com/b/Graphics/27386"})[0]["below"]])
        self.assertEqual(self.post(way={"name": "ebay.com/deals", "way": "human"})[0]["below"][1]["way"]["his"], True)
        self.assertNotIn("ebay.com/deals", [p["name"] for p in self.post(below={"of": "ebay.com", "name": "ebay.com/deals", "drop": True})[0]["below"]])
        site_rules.rule(self.base, "pay.ebay.com", "never")
        left = self.post(rule={"name": "ebay.com", "what": "", "drop": True})
        self.assertEqual([(r["name"], [p["name"] for p in r["below"]]) for r in left], [("ebay.com", ["pay.ebay.com"])])      # what he forbade stays forbidden


if __name__ == "__main__":
    unittest.main()
