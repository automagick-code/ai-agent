"""12-27 11:52, 12:02 and 14:00: every permission opens, each website can be set apart, buying up to a limit, and nothing is locked."""
import tempfile
import time
import unittest
from pathlib import Path

from core import act_rules as ar, options, site_own as so, site_rules


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))


class Acts(Base):
    def said(self, act, text, usual="no"):
        return ar.said(self.base, act, text, usual)[0]

    def test_install_yes_uninstall_ask(self):
        self.assertEqual(self.said("install", "winget install vlc"), "no")
        ar.change(self.base, {"part": "install.rest", "answer": "yes"})
        ar.change(self.base, {"part": "install.remove", "answer": "ask"})
        for text, want in (("winget install vlc", "yes"), ("winget uninstall vlc", "ask"), ("msiexec /x {A}", "ask"), ("winget install a; winget uninstall b", "ask")):
            self.assertEqual(self.said("install", text), want, text)
        ar.change(self.base, {"part": "install.rest", "answer": ""})
        self.assertEqual(self.said("install", "winget install vlc"), "no")
        self.assertEqual((self.said("delete", "Remove-Item a.txt", "yes"), self.said("live", "notepad", "yes")), ("yes", "yes"))
        with self.assertRaises(ValueError):
            ar.change(self.base, {"part": "install.nothing", "answer": "yes"})

    def test_a_line_of_his_one_time(self):
        ar.change(self.base, {"own": {"act": "install", "words": "install VideoLAN.VLC", "answer": "yes", "left": "1"}})
        self.assertEqual((self.said("install", "winget  install videolan.vlc -e"), self.said("install", "winget install other"), self.said("packages", "winget install VideoLAN.VLC")), ("yes", "no", "no"))
        ar.used(self.base, "winget install other")
        self.assertEqual(self.said("install", "winget install VideoLAN.VLC"), "yes")
        ar.used(self.base, "winget install VideoLAN.VLC")
        self.assertEqual(self.said("install", "winget install VideoLAN.VLC"), "no")
        self.assertTrue(ar.view(self.base)["own"][0]["over"])
        ar.change(self.base, {"own": {"act": "install", "words": "bitwarden", "answer": "yes", "until": "2020-01-01"}})
        self.assertEqual(self.said("install", "winget install bitwarden"), "no")
        for wrong in ({"words": "a"}, {"words": "abc", "left": "x"}, {"words": "abc", "answer": "maybe"}, {"words": "abc", "act": "x"}):
            with self.assertRaises(ValueError, msg=wrong):
                ar.change(self.base, {"own": {"act": "install", "answer": "yes", **wrong}})

    def test_every_part_belongs_to_a_row_and_what_was_locked_is_a_row(self):
        ids = {a[0] for a in options.ACTS}
        self.assertLessEqual(set(ar.PARTS), ids)
        self.assertLessEqual({"browser", "self"}, ids)
        self.assertEqual((options.default("do.self"), options.default("do.browser"), options.default("phone.may.money")), ("no", "no", "no"))


class Sites(Base):
    def test_one_website_apart_from_the_others(self):
        so.change(self.base, "https://shop.example.com/x", {"post": "yes", "cookies": "never", "note": "standard shipping"})
        usual = {"browser.post": "ask", "browser.pay": "ask", "browser.cookies": "reject"}.get
        mine, other = so.opt(self.base, "www.shop.example.com", usual), so.opt(self.base, "example.com", usual)
        self.assertEqual([mine(f"browser.{k}") for k in ("post", "pay", "cookies")], ["yes", "ask", "never"])
        self.assertEqual(other("browser.post"), "ask")
        so.change(self.base, "example.com", {"post": "never"})
        self.assertEqual(so.opt(self.base, "a.shop.example.com", usual)("browser.post"), "yes")      # the nearer name counts
        so.change(self.base, "shop.example.com", {"post": "", "cookies": "", "note": ""})
        self.assertEqual(list(so.load(self.base)), ["example.com"])
        for wrong in ({"post": "limit"}, {"most": "-1"}, {"most": "x"}, {"until": "soon"}, {"nothing": 1}):
            with self.assertRaises(ValueError, msg=wrong):
                so.change(self.base, "example.com", wrong)

    def test_prices(self):
        for text, want in (("$1,234.50", 1234.5), ("1.234,50 €", 1234.5), ("EUR 12", 12), ("£ 9.99", 9.99), ("1 234,00 €", 1234), ("$1,200", 1200)):
            self.assertEqual(so.prices(text), [want], text)
        self.assertEqual(so.prices("order 12345 for 2 people"), [])
        self.assertEqual(so.cost("Place order", "Item $5.00\nShipping $4.00\nOrder total: $9.00"), 9)
        self.assertEqual(so.cost("Buy now $19.99 was $29.99"), 29.99)      # in doubt the higher one
        self.assertIsNone(so.cost("Place order", "thank you"))

    def test_buying_up_to_a_limit(self):
        site_rules.rule(self.base, "shop.test", "use")
        buy = lambda page, name="Place order": so.why_not(self.base, "www.shop.test", {"name": name, "around": "", "fields": []}, page)      # noqa: E731
        self.assertIn("no amount", buy("Total $5"))
        so.change(self.base, "shop.test", {"pay": "limit", "most": "20", "words": "filters", "left": "1"})
        self.assertEqual(buy("Coffee filters\nTotal: $12.50"), "")
        self.assertIn("it costs 25", buy("Coffee filters\nTotal: $25"))
        self.assertIn("can not read", buy("Coffee filters"))
        self.assertIn("none of your words", buy("Television\nTotal: $12"))
        so.used(self.base, "shop.test", "Proceed to checkout")
        self.assertEqual(buy("filters Total: $12"), "")
        so.used(self.base, "shop.test", "Place order")
        self.assertIn("used up", buy("filters Total: $12"))
        so.change(self.base, "shop.test", {"left": "", "until": time.strftime("%Y-%m-%d")})
        self.assertEqual(buy("filters Total: $12"), "")
        so.change(self.base, "shop.test", {"until": "2020-01-01"})
        self.assertIn("ended", buy("filters Total: $12"))


if __name__ == "__main__":
    unittest.main()
