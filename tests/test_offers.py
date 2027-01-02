"""What a timed job has seen before (core/offers_page.py, offers.py, offers_run.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import agent_tools, agent_web, appdb, browse, job_results, offers, offers_page, offers_run, pages_seen, timers
from core.policy import NotRun

SHOP, DEALS = "https://shop.test/search?q=rtx", "https://deals.test/new"


def page(rows) -> str:
    return "<nav><ul>" + "".join(f"<li><a href='/c{i}'>A group of things {i} $5</a></li>" for i in range(20)) + "</ul></nav><p>Results</p><ul>" + "".join(
        f"<li class='item n{i}'><a href='/itm/90000{i}?hash=x{i}'><h3>Graphics card number {i}</h3></a><s>$999.00</s><span>{p}</span> <span>+$12.00 delivery</span><span>Pre-owned</span></li>" for i, p in rows) + "</ul><footer><a href='/x'>About us</a></footer>"


ROWS = [(i, f"${100 + i}.00") for i in range(10)]


class Page(unittest.TestCase):
    def test_the_offers_and_not_the_menu(self):
        got = offers_page.read(page(ROWS), SHOP)
        self.assertEqual(len(got), 10)
        self.assertEqual(got[3], {"key": "shop.test/itm/900003", "link": "https://shop.test/itm/900003?hash=x3", "title": "Graphics card number 3", "price": "$103.00", "state": "used"})

    def test_an_article_is_no_list(self):
        self.assertEqual(offers_page.read("<p>It costs $5.</p>" * 40 + "<ul>" + "<li><a href='/a'>Read this long article</a></li>" * 9 + "</ul>", SHOP), [])
        self.assertEqual(offers_page.read("<div><li></p></b>", SHOP), [])

    def test_the_same_offer_by_another_way_in(self):
        k = offers_page.key
        self.assertEqual(k("https://www.ebay.com/itm/a-card/123456789012?hash=1"), k("https://ebay.com/itm/123456789012?_trkparms=9#x"))
        self.assertNotEqual(k("https://f.test/viewtopic.php?t=12"), k("https://f.test/viewtopic.php?t=13"))


class Memory(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.enterContext(mock.patch.object(offers.home, "kept", lambda base: self.base))

    def note(self, rows, url=SHOP):
        return offers.note(self.base, 1, url, offers_page.read(page(rows), url))

    def count(self, got):
        return len(got["new"]), len(got["changed"]), len(got["same"]), got["gone"]

    def test_only_what_is_new(self):
        self.assertEqual(self.count(self.note(ROWS)), (10, 0, 0, 0))
        offers.shown(self.base, 1, [f"shop.test/itm/90000{i}" for i in range(10)])
        offers.done(self.base, 1, [{"link": "https://shop.test/itm/900005"}])
        got = self.note([(0, "$80.00"), *ROWS[1:9], (11, "$50.00")])
        self.assertEqual(self.count(got), (1, 1, 8, 1))
        text, keys = offers.words(SHOP, got)
        self.assertIn("$80.00 (was $100.00, cheaper)", text)
        self.assertIn("told to the user before", text)
        self.assertNotIn("number 3", text)
        self.assertEqual(len(keys), 2)

    def test_a_run_that_broke_off_loses_nothing(self):
        self.note(ROWS)
        self.assertEqual(self.count(self.note(ROWS)), (10, 0, 0, 0))
        _text, keys = offers.words(SHOP, self.note(ROWS), 4)      # six had no room
        offers.shown(self.base, 1, keys)
        offers.done(self.base, 1)
        self.assertEqual(self.count(self.note(ROWS)), (6, 0, 4, 0))

    def test_another_thing_to_look_for(self):
        offers.meant(self.base, 1, "cards")
        self.note(ROWS)
        offers.meant(self.base, 1, "cards")
        self.assertEqual(len(offers.load(self.base, 1)["places"]), 1)
        offers.meant(self.base, 1, "monitors")
        self.assertEqual(offers.load(self.base, 1)["places"], {})

    def test_the_table(self):
        offers.note(self.base, 1, SHOP, [{"key": "a/1", "link": "https://a/1", "title": "=cmd()", "price": "$1", "state": ""}])
        self.assertIn("'=cmd()", offers.table(self.base, 1))


class Run(unittest.TestCase):
    def setUp(self):
        self.base, self.work = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        self.web, self.read = {SHOP: page(ROWS)}, []
        self.enterContext(mock.patch.object(offers.home, "kept", lambda base: self.base))
        self.enterContext(mock.patch.object(agent_tools, "gate", lambda *a: None))
        self.enterContext(mock.patch.object(browse, "done", lambda a: None))

        def run(access, name, args):
            self.read.append(args["url"])
            if args["url"] not in self.web:
                raise ValueError("this page only shows a check for robots")
            agent_web.pages[args["url"]] = self.web[args["url"]]
            return "THE WHOLE PAGE"
        self.enterContext(mock.patch.object(agent_tools, "run", run))
        self.job = {"id": 1, "do": "work", "what": "look for cards", "name": "Cards", "folder": str(self.work)}

    def start(self, chat):
        self.access = NS(base=self.base, chat_id=chat)
        return offers_run.begin(self.access, self.job)

    def fetch(self, url=SHOP):
        args = {"url": url}
        return offers_run.before(self.access, "web_fetch", args) or offers_run.after(self.access, "web_fetch", args, agent_tools.run(self.access, "web_fetch", args))

    def end(self, chat, text, bad=False):
        return offers_run.end(self.base, self.job, chat, job_results.read(text), bad)

    def test_two_runs(self):
        self.assertEqual(self.start("r1"), "")
        self.assertIn("THE WHOLE PAGE", said := self.fetch())
        self.assertIn("keeps the 10 offers", said)
        self.end("r1", "RESULT: nothing\nSHORT: none")
        self.assertIn("Graphics card number 1", (self.work / "Cards - offers.csv").read_text(encoding="utf-8"))
        self.web[SHOP] = page([*ROWS, (12, "$60.00")])
        said = self.start("r2")
        self.assertIn("1 new, 0 with another price or state, 10 the same", said)
        self.assertIn("number 12", said)
        n = len(self.read)
        self.assertIn("call the same once more", self.fetch())
        self.assertEqual(len(self.read), n)            # nothing was loaded for it
        self.assertEqual(self.fetch(), "THE WHOLE PAGE")
        self.end("r2", "RESULT: found\nSHORT: one\nITEM: card | $60 | https://shop.test/itm/9000012 | cheap")
        self.assertIn("Nothing is new on them", self.start("r3"))

    def test_a_run_that_stops_still_has_a_result(self):
        self.start("r1")
        self.fetch()
        got = self.end("r1", "It was stopped after 180 minutes.", True)
        self.assertTrue(got["found"])
        self.assertEqual(len(got["items"]), 10)
        self.assertIn("has not judged them", got["text"])
        self.assertIn("10 new", self.start("r2"))      # and they come once more

    def test_a_check_for_humans_is_named_and_left(self):
        self.start("r1")
        self.fetch()
        self.end("r1", "RESULT: nothing")
        del self.web[SHOP]
        said = self.start("r2")
        self.assertIn("could not read these", said)
        self.assertIn("check for robots", said)
        self.assertNotIn("Nothing is new", said)
        self.assertIn("check for robots", offers.view(self.base, 1)["places"][0]["bad"])

    def test_switched_off_and_no_job(self):
        self.job["remember"] = False
        self.assertEqual(self.start("r1"), "")
        self.assertEqual(self.fetch(), "THE WHOLE PAGE")
        self.access = NS(base=self.base, chat_id="c1")
        self.assertEqual(self.fetch(), "THE WHOLE PAGE")

    def test_one_offer_with_others_below_it_is_no_list(self):
        self.start("r1")
        self.fetch()
        self.web[one := "https://shop.test/itm/900001?hash=1"] = page(ROWS)
        self.assertEqual(self.fetch(one), "THE WHOLE PAGE")
        self.assertEqual(len(offers.load(self.base, 1)["places"]), 1)


ARTICLE = "<h1>Prices of memory</h1>" + "".join(f"<p>Line {i} tells something about memory modules and what they cost now.</p>" for i in range(40)) + "<p>3 hours ago, 1,204 views</p><p>Best kit: $80</p>"


class AnyPage(Run):
    URL = "https://news.test/memory"

    def second(self, text):
        self.web[self.URL] = ARTICLE
        self.start("r1")
        self.assertEqual(self.fetch(self.URL), "THE WHOLE PAGE")
        self.end("r1", "RESULT: nothing")
        self.web[self.URL] = text
        self.start("r2")
        return self.fetch(self.URL)

    def test_the_same(self):
        said = self.second(ARTICLE.replace("3 hours ago, 1,204 views", "5 hours ago, 1,377 views"))
        self.assertIn("NOTHING HAS CHANGED", said)
        self.assertLess(len(said), 2200)
        self.assertEqual(self.fetch(self.URL), "THE WHOLE PAGE")      # asked once more

    def test_only_the_lines_that_changed(self):
        said = self.second(ARTICLE.replace("$80", "$65"))
        self.assertIn("1 lines are new, 1 are gone", said)
        self.assertIn("Best kit: $65", said)

    def test_another_page_by_now(self):
        self.assertEqual(self.second("".join(f"<p>Entirely other words number {i} about gardens and the trees in them</p>" for i in range(90))), "THE WHOLE PAGE")

    def test_it_does_not_come(self):
        self.second(ARTICLE)
        said = offers_run.failed(self.access, "web_fetch", {"url": self.URL}, "timed out")
        self.assertIn("timed out", said)
        self.assertIn("may be out of date", said)
        self.assertEqual(offers_run.failed(self.access, "web_fetch", {"url": "https://x.test"}, "timed out"), "")

    def test_forgotten_with_the_job(self):
        self.second(ARTICLE)
        self.assertEqual(offers.view(self.base, 1)["pages"], 1)
        offers.forget(self.base, 1)
        self.assertEqual(offers.view(self.base, 1)["pages"], 0)


if __name__ == "__main__":
    unittest.main()
