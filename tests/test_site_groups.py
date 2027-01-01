"""What counts on a kind of website, and the cookies of websites he closes (core/site_groups.py, site_mine.py; his words 12-29 23:18)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import options_fixed
from core import options, site_groups, site_lists, site_mine, site_own, site_rules

RANK = {"big.com": 50, "shop.com": 40_000, "less.com": 600_000}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base, self.set = Path(tmp.name), {}
        look = lambda base, host: mock.Mock(ranked=True, good=[], bad=[], ads=[], rank=RANK.get(site_rules.whole(host), 0))      # noqa: E731
        p = mock.patch.object(site_lists, "look", look)
        p.start()
        self.addCleanup(p.stop)

    def opt(self, id_):
        return options.Options({"agent": self.set})(id_)

    def on(self, host, row):
        return site_own.opt(self.base, host, self.opt)("browser." + row)


class Kinds(Base):
    def test_the_nearest_counts(self):
        self.assertEqual([site_groups.of(self.base, h) for h in ("www.big.com", "shop.com", "less.com", "tiny.org")], ["top10k", "top100k", "top1m", "unknown"])
        self.set["browser.post"] = "words"
        site_groups.change(self.base, self.opt, "top100k", {"post": "yes"})
        self.assertEqual([self.on(h, "post") for h in ("big.com", "shop.com")], ["words", "yes"])
        site_rules.rule(self.base, "shop.com", "login")      # a login comes before how well known it is
        self.assertEqual(self.on("shop.com", "post"), "words")
        site_groups.change(self.base, self.opt, "login", {"post": "ask"})
        self.assertEqual(self.on("shop.com", "post"), "ask")
        site_own.change(self.base, "shop.com", {"post": "never"})      # and the one website before all
        self.assertEqual(self.on("shop.com", "post"), "never")
        site_groups.change(self.base, self.opt, "login", {"post": ""})
        self.assertNotIn("post", site_groups.load(self.base, self.opt)["login"])

    def test_his_rows_of_before_go_on(self):
        self.assertEqual([site_groups.go(self.base, h, self.opt) for h in ("big.com", "shop.com", "less.com", "tiny.org")], ["yes", "yes", "read", "read"])
        self.set["browser.top"] = "10k"
        self.assertEqual(site_groups.go(self.base, "shop.com", self.opt), "read")
        self.set["browser.sites"] = "ask"              # asked for each: the old row for small ones never made that weaker
        self.assertEqual(site_groups.go(self.base, "tiny.org", self.opt), "ask")
        self.assertFalse(site_groups.free(self.base, self.opt))

    def test_one_kind_apart_and_the_others_stay(self):
        site_groups.change(self.base, self.opt, "unknown", {"go": "no"})
        self.assertEqual([site_groups.go(self.base, h, self.opt) for h in ("less.com", "tiny.org")], ["read", "no"])
        self.assertEqual(site_groups.load(self.base, self.opt)["login"], {"mine": "keep"})
        for bad in ({"go": "often"}, {"nonsense": "yes"}, {"pay": "limit"}):
            with self.assertRaises(ValueError):
                site_groups.change(self.base, self.opt, "unknown", bad)


class Cookies(Base):
    def closed(self, host, maybe=False):
        return site_mine.closed(self.base, self.opt, host, maybe)["how"]

    def test_off_as_it_comes(self):
        self.assertFalse(site_mine.on(self.base, self.opt))
        self.assertEqual(self.closed("news.shop.com"), "keep")

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_a_login_stays(self):
        self.set["browser.mine"] = "clean"
        self.assertTrue(site_mine.on(self.base, self.opt))
        self.assertEqual(self.closed("shop.com"), "clean")
        site_mine.signed(self.base, "www.shop.com")
        self.assertEqual(self.closed("news.shop.com"), "keep")
        site_mine.say(self.base, "shop.com", "no")      # his word is the last one
        site_mine.signed(self.base, "shop.com")
        self.assertEqual(self.closed("shop.com"), "clean")

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_not_sure_stays_and_is_asked_once(self):
        self.set["browser.mine"] = "clean"
        self.assertEqual(self.closed("less.com", True), "keep")
        self.assertEqual(site_mine.view(self.base)["maybe"], ["less.com"])
        site_mine.say(self.base, "less.com", "no")
        self.assertEqual((self.closed("less.com", True), site_mine.view(self.base)["maybe"]), ("clean", []))

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_one_website_apart(self):
        site_own.change(self.base, "tiny.org", {"mine": "clean"})
        self.assertTrue(site_mine.on(self.base, self.opt))
        self.assertEqual((self.closed("tiny.org", True), self.closed("shop.com")), ("clean", "keep"))
        self.assertEqual(site_mine.closed(self.base, self.opt, "127.0.0.1", False)["how"], "keep")

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_the_small_message(self):
        self.assertFalse(site_mine.view(self.base, self.opt)["on"])
        self.set["browser.mine"] = "show"
        self.assertTrue(site_mine.view(self.base, self.opt)["on"])
        site_mine.done(self.base, "news.com", 12, "clean")
        site_mine.done(self.base, "none.com", 0, "clean")      # nothing to tell
        site_mine.done(self.base, "shop.com", 3, "show")
        self.assertEqual([r[1:] for r in site_mine.news(self.base, self.opt)], [["news.com", 12, "clean"], ["shop.com", 3, "show"]])
        with mock.patch.object(site_mine.time, "time", lambda now=site_mine.time.time(): now + 300):
            self.assertEqual(site_mine.news(self.base, self.opt), [])
        self.set["browser.mine_tell"] = False
        self.assertEqual(site_mine.news(self.base, self.opt), [])


if __name__ == "__main__":
    unittest.main()
