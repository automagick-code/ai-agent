"""Lists of good and bad websites: reading them, keeping them, and what follows for the browser, for reading and for search. No real net: the lists are made here."""
import io
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import agent_tools, agent_web, browse, browse_gate, his_hands, options, search_chain, site_check, site_feeds, site_lists, site_rules, site_update
from core.policy import NotRun
from web import api_browser, api_ext, api_site_lists

RANK = "".join(f"{n},{name}\r\n" for n, name in enumerate(["google.com", "ebay.com", "shop.test", *(f"r{i}.test" for i in range(200_000))], 1))


def zipped(text):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("top-1m.csv", text)
    return out.getvalue()


class Folder(unittest.TestCase):
    ranking = None

    def setUp(self):
        site_rules._chat.clear()
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "config").mkdir()
        self.set = {"browser.on": True, "browser.sites": "yes", "browser.small": "read", "browser.top": "100k", "tool.browser": "on"}
        self.access = NS(base=self.base, chat_id="s", modes={"web": "on"}, opt=lambda k: self.set.get(k, "words" if k.startswith("browser.") else options.Options({})(k)), project=None)
        before = agent_web.home
        self.addCleanup(setattr, agent_web, "home", before)

    def lists(self, ranked=True):
        site_lists.write(self.base, "hagezi", ["evil.com", "bad.shared-place.com"], False)
        site_lists.write(self.base, "urlhaus", ["evil.com"], False)
        site_lists.write(self.base, "ads", ["ads.example.com", "tracker.net"], False)
        if ranked:
            type(self).ranking = self.ranking or site_feeds.read(zipped(RANK), "rank")
            site_lists.write(self.base, "tranco", self.ranking, True)

    def app(self):
        return NS(base=self.base, settings=NS(load=lambda: {"agent": {}}))


class Reading(unittest.TestCase):
    def test_every_way_of_writing(self):
        text = b"\xef\xbb\xbf# a list\n! note\n[Adblock Plus]\nEvil.com\n*.wild.com\n0.0.0.0 host.com www.second.com # why\n127.0.0.1 localhost\n||block.com^\n||doc.com^$document\n::1 ip6-localhost\n1.2.3.4\n1.2.3.4:81\n\xc3\xa4rger.de\n"
        self.assertEqual(site_feeds.read(text, "bad"), ["evil.com", "wild.com", "host.com", "second.com", "block.com", "doc.com", "xn--rger-koa.de"])

    def test_what_many_share_is_not_closed(self):
        self.assertEqual(site_feeds.read(b"github.io\nsites.google.com\nco.uk\ngoogle.com\nann.github.io\nevil.com", "bad"), ["ann.github.io", "evil.com"])

    def test_broken_ones(self):
        for data, least in ((b"", 1), (b"<!doctype html><p>sorry", 1), (b"evil.com\n", 5), (b"just some words\nand some more\nevil.com", 1), (b"google.com\nebay.com\nyahoo.com\nevil.com", 1), (b"PK\x03\x04nothing", 1), (b"\x1f\x8bnothing", 1), (b"a.com##.ad\nb.com##.ad\n", 1)):
            with self.assertRaises(site_feeds.Broken, msg=data):
                site_feeds.read(data, "bad", least)
        with self.assertRaises(site_feeds.Broken):
            site_feeds.read(b"1,nobody.test\n2,else.test", "rank")

    def test_only_https_and_no_home_network(self):
        for url in ("http://lists.example.com/x", "file:///c:/x", "https://127.0.0.1/x"):
            with self.assertRaises(ValueError):
                site_feeds.address(url)


class Keeping(Folder):
    def test_quick_and_right(self):
        self.lists()
        self.assertEqual(site_lists.look(self.base, "www.google.com")[0], 1)
        self.assertEqual(site_lists.look(self.base, "signin.ebay.com").rank, 2)
        self.assertEqual(site_lists.look(self.base, "r199999.test").rank, 200_003)
        self.assertEqual(site_lists.look(self.base, "a.b.evil.com").bad, ("HaGeZi threat feeds", "URLhaus"))
        self.assertEqual(site_lists.look(self.base, "notevil.com").bad, ())
        self.assertEqual((site_lists.look(self.base, "shared-place.com").bad, site_lists.look(self.base, "x.bad.shared-place.com").bad), ((), ("HaGeZi threat feeds",)))
        began = time.perf_counter()
        for n in range(1000):
            site_lists.look(self.base, f"www.r{n}.test")
        self.assertLess(time.perf_counter() - began, 1)      # below a millisecond each

    def test_a_damaged_file_counts_as_none(self):
        self.lists(False)
        path = site_lists.path_of(self.base, "hagezi")
        path.write_bytes(path.read_bytes()[:-3])
        self.assertEqual(site_lists.look(self.base, "evil.com").bad, ("URLhaus",))
        site_lists.path_of(self.base, "urlhaus").write_bytes(b"")
        self.assertEqual(site_lists.look(self.base, "evil.com").bad, ())

    def fetch(self, data, his=False, tag="t1"):
        feed = {**site_feeds.FEEDS[1], "least": 3}
        with mock.patch.object(site_feeds, "fetch", return_value=(data, tag) if data is not None else None) as asked:
            site_update.now["stop"] = False
            site_update.fetch(self.base, feed, his)
        return asked.call_args, site_lists.state(self.base)["got"]["hagezi"]

    def test_a_good_list_never_makes_room_for_a_bad_one(self):
        good = "\n".join(f"e{n}.com" for n in range(20)).encode()
        _a, got = self.fetch(good)
        self.assertEqual((got["n"], got["error"]), (20, ""))
        for bad in (b"", b"<html>", b"e1.com\ne2.com\ne3.com\ne4.com"):
            asked, got = self.fetch(bad)
            self.assertIn("still counts", got["error"])
            self.assertEqual(asked[0][1], "t1")
            self.assertTrue(site_lists.look(self.base, "e19.com").bad)
        asked, got = self.fetch(None)                 # the same as last time
        self.assertEqual((got["error"], got["n"]), ("", 20))
        _a, got = self.fetch(b"e1.com\ne2.com\ne3.com\ne4.com", his=True)      # he pressed: a shorter one is taken
        self.assertEqual((got["n"], site_lists.look(self.base, "e19.com").bad), (4, ()))

    def test_the_second_address_and_the_stop(self):
        class Answer(io.BytesIO):
            headers = {"ETag": "x"}
        def answer(request, timeout=0):
            if "first" in request.full_url:
                raise OSError("no answer")
            return Answer(b"evil.com")
        with mock.patch.object(site_feeds, "_open", answer):
            self.assertEqual(site_feeds.fetch(["https://first.test/", "https://second.test/"]), (b"evil.com", "x"))
            def stop(_got, _size):
                raise site_update.Stopped()
            with self.assertRaises(site_update.Stopped):
                site_feeds.fetch(["https://second.test/", "https://third.test/"], step=stop)

    def test_when_it_is_time(self):
        every = [f["id"] for f in site_feeds.FEEDS]
        self.assertEqual([f["id"] for f in site_update.due(self.base)], every)
        self.lists()
        site_lists.change(self.base, lambda d: {"got": {i: {"at": time.time() - 2 * 86400} for i in every}, "off": ["phishing"]})
        self.assertEqual([f["id"] for f in site_update.due(self.base)], ["hagezi", "urlhaus", "ads", "popups"])      # the ranking is good for a month
        site_lists.change(self.base, lambda d: {"got": {i: {**g, "error": "x", "tried": time.time()} for i, g in d["got"].items()}})
        self.assertEqual(site_update.due(self.base), [])

    def test_the_page(self):
        app, call = self.app(), lambda body: api_site_lists.post(self.app(), {"body": body})
        self.assertEqual((api_site_lists.get(app, {})["auto"], {r["here"] for r in api_site_lists.get(app, {})["rows"]}), (False, {False}))
        with mock.patch.object(site_update, "update", return_value=True) as work:
            self.assertTrue(call({"fetch": "all"})["auto"])
            self.assertEqual((len(work.call_args[0][1]), work.call_args[1]), (6, {"his": True}))
        got = call({"add": {"name": "Mine", "url": "https://lists.example.com/a.txt", "kind": "good"}})["rows"][-1]
        self.assertEqual((got["name"], got["own"], got["from"]), ("Mine", True, "lists.example.com"))
        for bad in ({"name": "x", "url": "http://lists.example.com/b", "kind": "bad"}, {"name": "x", "url": "https://lists.example.com/a.txt", "kind": "bad"}, {"name": "x", "url": "https://lists.example.com/c", "kind": "rank"}):
            with self.assertRaises(ValueError):
                call({"add": bad})
        site_lists.write(self.base, got["id"], ["good.test"], False)
        self.assertEqual(site_lists.look(self.base, "good.test").good, ("Mine",))
        self.assertFalse(site_check.small(self.base, "good.test", self.access.opt))
        self.assertTrue(site_check.small(self.base, "else.test", self.access.opt))      # only a list of good ones: the rest is unknown
        self.assertFalse(next(r for r in call({"on": {"id": "ads", "on": False}})["rows"] if r["id"] == "ads")["on"])
        self.assertEqual(len(call({"drop": got["id"]})["rows"]), 6)
        self.lists(False)
        self.assertFalse(call({"clear": True})["auto"])
        self.assertEqual(site_lists.look(self.base, "evil.com").bad, ())


class Rule(Folder):
    def gate(self, url):
        return browse_gate._gate(self.access, {"op": "open", "url": url})

    def test_without_lists_all_stays(self):
        self.assertIsNone(self.gate("https://evil.com/"))
        self.assertIsNone(self.gate("https://nobody.example.org/setup.exe"))
        self.lists(False)                             # warning lists only: nobody is unknown
        self.assertIsNone(self.gate("https://nobody.example.org/"))

    def test_bad_ones_and_his_word(self):
        self.lists()
        for way in ("yes", "ask"):
            self.set["browser.sites"] = way
            with self.assertRaisesRegex(NotRun, "warning list.*URLhaus"):
                self.gate("https://www.evil.com/")
            with self.assertRaisesRegex(NotRun, "ads"):
                self.gate("https://x.tracker.net/")
        self.set["browser.sites"] = "yes"
        site_rules.rule(self.base, "evil.com", "use")      # his list wins, both ways
        self.assertIsNone(self.gate("https://www.evil.com/"))
        site_rules.rule(self.base, "google.com", "never")
        self.assertEqual(self.gate("https://www.google.com/")["about"][0][:2], ("browser.sites", "google.com"))

    def test_a_website_nobody_knows(self):
        self.lists()
        self.assertIsNone(self.gate("https://www.shop.test/"))
        self.assertIsNone(self.gate("https://tiny.example.org/"))
        self.assertIn("download 'setup.exe'", self.gate("https://tiny.example.org/a/setup.exe?x=1")["summary"])
        self.assertIsNone(self.gate("https://www.shop.test/setup.exe"))
        self.set["browser.small"] = "ask"
        self.assertIn("work in your browser on example.org", self.gate("https://tiny.example.org/")["summary"])
        self.assertIsNone(self.gate("https://r50000.test/"))
        self.set["browser.top"] = "10k"
        self.assertIsNotNone(self.gate("https://r50000.test/"))
        self.set["browser.small"] = "no"
        self.assertIn("work in your browser", self.gate("https://tiny.example.org/")["summary"])
        self.set["browser.small"] = "yes"
        self.assertIsNone(self.gate("https://tiny.example.org/"))

    def tab(self, url, **d):
        tab = NS(id=1, his=False, held="", said=[], wants={}, passed=None, within=False, small=False, left=0, url=lambda: url, state=lambda: None)
        tab.describe = lambda n: {"kind": "button", "name": "Buy now", "code": "", "href": "", "around": "", "submits": False, "method": "", "secrets": 0, "card": False, "dirty": False, "fields": [], "key": "k", **d}
        tab.leave = lambda: setattr(tab, "left", 1)
        browse._tabs[browse._key(self.access)] = tab
        self.addCleanup(browse._tabs.clear)
        return tab

    def test_it_only_reads_there(self):
        self.lists()
        press = lambda op="click": browse_gate._gate(self.access, {"op": op, "number": 1})
        tab = self.tab("https://tiny.example.org/", name="Show more")
        card = press()
        self.assertIn("press 'Show more' on tiny.example.org", card["summary"])
        self.assertEqual(card["about"][0][:2], ("browser.sites", "example.org"))
        self.assertTrue(tab.small)
        self.assertIn("write into", press("fill")["summary"])
        self.assertIsNone(browse_gate._gate(self.access, {"op": "read"}))
        self.tab("https://tiny.example.org/", kind="link", name="Next article", href="https://tiny.example.org/2")
        self.assertIsNone(press())                    # a plain link is reading
        self.tab("https://tiny.example.org/", kind="link", name="Get it", href="https://tiny.example.org/setup.zip")
        self.assertIsNotNone(press())
        self.tab("https://www.shop.test/", name="Show more")
        self.assertIsNone(press())
        self.tab("https://www.shop.test/", kind="link", name="More", href="https://evil.com/x")
        with self.assertRaisesRegex(NotRun, "leads there"):
            press()

    def test_his_yes_puts_it_on_his_list(self):
        self.lists()
        tab = self.tab("https://tiny.example.org/", kind="textbox", name="Search")
        tab.fill, tab.what = lambda n, text, rests=None: text, ""
        self.assertIsNotNone(browse_gate._gate(self.access, {"op": "fill", "number": 1}))
        browse._run(self.access, {"op": "fill", "number": 1, "text": "x"})
        self.assertEqual((site_rules.rules(self.base), site_rules.listed(self.base, self.access.chat_id)), ({}, ["example.org"]))      # once = in this chat; for good is a button of its own
        self.assertIsNone(browse_gate._gate(self.access, {"op": "fill", "number": 1}))

    def test_a_page_that_sends_on_to_a_bad_one(self):
        self.lists()
        tab = self.tab("https://evil.com/")
        with self.assertRaisesRegex(NotRun, "warning list"):
            browse.here(self.access, tab)
        self.assertEqual(tab.left, 1)
        tab = self.tab("about:blank")
        tab.held = "https://evil.com/login"
        self.assertIn("warning list", browse._page(self.access, tab))
        with self.assertRaisesRegex(NotRun, "warning list"):
            browse.here(self.access, tab)
        site = lambda name: api_ext.route(self.app(), "/ext/site", {"site": name})["stop"]
        self.assertEqual([site(x) for x in ("evil.com", "x.tracker.net", "tiny.example.org", "www.google.com", "127.0.0.1")], [True, True, False, False, False])
        site_rules.rule(self.base, "evil.com", "use")
        self.assertFalse(site("evil.com"))

    def test_mouse_and_keyboard_too(self):
        self.lists()
        hand = his_hands.Guard.__new__(his_hands.Guard)
        hand.access, hand.own, hand.host = self.access, False, "tiny.example.org"
        d = {"kind": "button", "name": "Show more", "href": "", "around": "", "submits": False, "method": "", "secrets": 0, "card": False, "dirty": False}
        with self.assertRaisesRegex(NotRun, "only reads"):
            hand._button(d)
        with self.assertRaisesRegex(NotRun, "op fill"):
            hand._writes({**d, "kind": "textbox"})
        hand.host = "www.shop.test"
        hand._button(d)
        hand._writes({**d, "kind": "textbox"})


class Reads(Folder):
    def test_reading_and_searching(self):
        self.lists()
        agent_web.home = self.base
        for url in ("https://evil.com/a", "evil.com", "www.tracker.net/x"):
            with self.assertRaises((NotRun, ValueError)) as said:
                agent_tools.run(self.access, "web_fetch", {"url": url if "://" in url or url.startswith("www.") else "https://" + url})
            self.assertIsInstance(said.exception, NotRun)
        with self.assertRaisesRegex(NotRun, "warning list"):      # also where a page sends on to
            agent_web._Redirect().redirect_request(None, None, 302, "", {}, "https://evil.com/")
        rows = [{"url": u, "title": u, "text": ""} for u in ("https://evil.com/", "https://www.google.com/x", "https://tiny.example.org/", "https://ads.example.com/")]
        said = search_chain._format(rows, "[found]", self.access.opt)
        self.assertNotIn("evil.com", said)
        self.assertIn("2 results left out", said)
        self.assertIn("https://tiny.example.org/  (a little-known website)", said)
        self.assertEqual(said.count("little-known"), 1)

    def test_the_words_in_his_list(self):
        self.lists()
        for name in ("evil.com", "ebay.com", "tiny.org", "r150000.test"):
            site_rules.rule(self.base, name, "use")
        self.assertEqual({r["name"]: r["word"] for r in api_browser._sites(self.base, self.access.opt)},
                         {"evil.com": "on a warning list (HaGeZi threat feeds, URLhaus)", "ebay.com": "well known (rank 2)", "tiny.org": "unknown", "r150000.test": "unknown (rank 150,004)"})

    def test_the_million_well_known_ones_are_let_in(self):
        """12-28 23:39: "make sure that it is not barring the top 1 million"."""
        self.lists()
        site_rules.rule(self.base, "mine.test", "never")
        opt = lambda k: {"browser.sites": "yes", "browser.small": "read", "browser.top": "100k"}.get(k)      # noqa: E731
        say = lambda name: site_check.verdict(self.base, name, opt)      # noqa: E731
        self.assertEqual((say("https://www.ebay.com/x")["good"], say("ebay.com")["say"]), (True, "opened: well known (rank 2). It counts as: The biggest ones (first 10,000)"))
        self.assertIn("blocked: on a warning list", say("evil.com")["say"])
        self.assertIn("only to read", say("tiny.org")["say"])
        self.assertFalse(say("mine.test")["good"])


if __name__ == "__main__":
    unittest.main()
