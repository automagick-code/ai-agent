"""Cleaning up after a website (core/site_forget.py, extension/forget.js). His word 12-29 00:59: "configurable per site or for all sites"."""
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

from core import options_fixed
from core import browse, options, site_forget, site_own, site_visits
from web import api_ext


class Forget(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(browse._tabs.clear)
        self.base, self.agent = Path(tmp.name), {}
        (self.base / "config").mkdir()
        self.app = SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: {"agent": self.agent}))
        self.opt = lambda id_: options.Options({"agent": self.agent})(id_)

    def test_off_as_it_comes(self):
        self.assertFalse(site_forget.anywhere(self.base, self.opt))
        self.assertEqual(site_forget.of(self.base, self.opt, "www.newegg.com")["how"], "no")

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_for_one_website_and_for_all(self):
        site_own.change(self.base, "newegg.com", {"forget": "new", "wait": "5"})
        self.assertTrue(site_forget.anywhere(self.base, self.opt))
        self.assertEqual(site_forget.of(self.base, self.opt, "secure.newegg.com"), {"site": "newegg.com", "how": "new", "wait": 5})
        self.assertEqual(site_forget.of(self.base, self.opt, "ebay.co.uk")["how"], "no")
        self.agent.update({"browser.forget": "all", "browser.forget_wait": 60})
        site_own.change(self.base, "bank.com", {"forget": "no"})
        self.assertEqual(site_forget.of(self.base, self.opt, "pages.ebay.co.uk"), {"site": "ebay.co.uk", "how": "all", "wait": 60})
        self.assertEqual(site_forget.of(self.base, self.opt, "bank.com")["how"], "no")

    def test_pages_on_this_pc_are_left_alone(self):
        self.agent["browser.forget"] = "all"
        for host in ("127.0.0.1", "localhost", ""):
            self.assertEqual(site_forget.of(self.base, self.opt, host)["how"], "no", host)

    def test_what_it_did_stands_in_the_list(self):
        api_ext.route(self.app, "/ext/cleaned", {"site": "newegg.com", "cookies": 3, "whole": True})
        api_ext.route(self.app, "/ext/cleaned", {"site": "newegg.com", "his": True})
        did = [text for _at, text in site_visits.load(self.base)["newegg.com"]["did"]]
        self.assertEqual(did, ["cleaned up: 3 cookies and all else it had stored", "did not clean up: you had this website open yourself"])
        self.assertEqual(api_ext.route(self.app, "/ext/forget", {"site": "a b"})["how"], "no")

    def test_its_tab_goes_at_the_end_of_the_job(self):
        access = SimpleNamespace(base=self.base, chat_id="c", opt=self.opt, trial=False)
        browse._tabs[browse._key(access)] = SimpleNamespace(url=lambda: "https://www.newegg.com/p", his=False)
        self.assertFalse(browse.cleans(access))
        self.agent["browser.forget"] = "new"
        self.assertTrue(browse.cleans(access))
        browse._tabs[browse._key(access)].his = True
        self.assertFalse(browse.cleans(access))

    def test_the_extension_may_do_it(self):
        manifest = json.loads((Path(__file__).parent.parent / "extension" / "manifest.json").read_text(encoding="utf-8"))
        self.assertLessEqual({"cookies", "browsingData"}, set(manifest["permissions"]))


if __name__ == "__main__":
    unittest.main()
