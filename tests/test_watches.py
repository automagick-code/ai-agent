"""Watch this for me (core/watches.py), and what worked becomes a job flow (core/keep_way.py)."""
import json
import time
import unittest
from unittest import mock

from core import activity, appdb, browse, diary, did, flows, keep_way, site_own, timers, transcript, watches
from tests import test_activity


class Watch(test_activity.Log):
    def setUp(self):
        super().setUp()
        appdb.open_db(self.base)
        self.told = []
        self.enterContext(mock.patch.object(timers, "tell", lambda base, chat, text, title, **k: self.told.append(text)))
        self.enterContext(mock.patch.object(flows, "folder", lambda base: self.base / "flows"))

    def look(self, e, said, tool="Used RTX 5070, $519.99, free shipping. Another one: $1,299.00"):
        def work(chat, message):
            self.message = message
            transcript.save(self.base, chat, "", [{"role": "user", "content": message}, {"role": "tool", "content": tool}, {"role": "assistant", "content": said}])
            return said
        timers.ring(self.base, e, work)
        return next(r for r in timers.rows(self.base) if r["id"] == e["id"])

    def add(self, **more):
        return timers.add(self.base, {"do": "watch", "what": "the lowest price of a used RTX 5070", "every": "days", **more})

    def test_quiet_until_it_matters(self):
        e = self.add(tell="below", limit="$500", url="ebay.com/x")
        self.assertEqual((e["limit"], e["url"]), (500, "https://ebay.com/x"))
        self.look(e, "Found it.\nVALUE: $519.99\nSOURCE: https://ebay.com/x")
        self.assertIn("Now: **$519.99**", self.told[-1])
        self.assertIn("Watch this for me", self.message)
        self.look(e, "VALUE: 519.99")
        self.assertEqual(len(self.told), 1)
        row = self.look(e, "VALUE: **$489.00**", "now $489.00")
        self.assertIn("$489.00", self.told[-1])
        self.assertEqual([x["value"] for x in row["seen"]], ["$519.99", "519.99", "$489.00"])
        self.look(e, "VALUE: $489.00", "now $489.00")
        self.assertEqual(len(self.told), 2)

    def test_a_value_it_never_read_does_not_count(self):
        e = self.add()
        self.look(e, "VALUE: $450.00")
        self.assertIn("did not stand in anything it had read", self.told[-1])
        for _ in range(2):
            row = self.look(e, "The page asks for a login.\nVALUE: not found")
        self.assertEqual((len(self.told), row["missed"], row.get("seen", [])), (2, 3, []))
        self.assertIn("3 times in a row", self.told[-1])

    def test_numbers_as_they_are_written(self):
        for text, n in (("$1,299.00 USD", 1299), ("1.299,00 €", 1299), ("519,99", 519.99), ("1,299", 1299), ("$5", 5), ("sold out", None)):
            self.assertEqual(watches.number(text), n, text)
        self.assertEqual(watches.read("x\n- **VALUE:** `v1.2.3`"), ("v1.2.3", ""))
        with self.assertRaises(ValueError):
            self.add(every="", date="2031-01-01")
        with self.assertRaises(ValueError):
            self.add(tell="below")


class Keep(test_activity.Log):
    def test_what_worked_becomes_the_way_for_the_website(self):
        appdb.open_db(self.base)
        self.enterContext(mock.patch.object(flows, "folder", lambda base: self.base / "flows"))
        desk = self.desk()
        browse._tabs[browse._key(desk.access)] = mock.Mock(url=lambda: "https://www.newegg.com/p/1", his=False, private=False)
        self.addCleanup(browse._tabs.clear)
        for op, said in (("open", "opened newegg.com/gpu"), ("fill", 'searched for "rtx 5070"'), ("click", 'pressed "Price: low to high"'), ("read", "read the page")):
            with mock.patch("core.browse.run", lambda a, b, said=said: did.note(a, said, url="https://www.newegg.com/p/1") or "ok"):
                desk.execute("browser", {"op": op, "number": 1, "url": "https://www.newegg.com/gpu" if op == "open" else ""})
        with mock.patch("core.browse.run", side_effect=ValueError("gone")), self.assertRaises(ValueError):
            desk.execute("browser", {"op": "click", "number": 9})
        with activity.db(self.base) as con:
            key = con.execute("SELECT run FROM acts LIMIT 1").fetchone()["run"]
        self.assertTrue(diary.one(self.base, key))
        name = keep_way.keep(self.base, key, "On newegg", "newegg.com")
        kept = (self.base / "flows" / f"{name}.md").read_text()
        self.assertIn("1. Open https://newegg.com/gpu\n2. Search there for what is wanted this time (last time: \"rtx 5070\").\n3. Press \"Price: low to high\".", kept)
        self.assertNotIn("number 9", kept)
        self.assertEqual(site_own.of(self.base, "www.newegg.com")["flow"], "On newegg")
        self.assertIn("On newegg.md", keep_way.told(self.base, "www.newegg.com"))
        self.assertEqual(keep_way.told(self.base, "ebay.com"), "")


class ByWord(Keep):
    def went(self, steps=4):
        appdb.open_db(self.base)
        self.enterContext(mock.patch.object(flows, "folder", lambda base: self.base / "flows"))
        desk = self.desk()
        browse._tabs[browse._key(desk.access)] = mock.Mock(url=lambda: "https://www.newegg.com/p/1", his=False, private=False)
        self.addCleanup(browse._tabs.clear)
        for op, said in (("open", "opened newegg.com/gpu"), ("fill", 'searched for "rtx 5070"'), ("click", 'pressed "Used"'), ("click", 'pressed "Sort"'))[:steps]:
            with mock.patch("core.browse.run", lambda a, b, said=said: did.note(a, said, url="https://www.newegg.com/p/1") or "ok"):
                desk.execute("browser", {"op": op, "number": 1, "url": "https://www.newegg.com/gpu" if op == "open" else ""})
        self.how = "ask"
        opt = desk.access.opt
        desk.access.opt = lambda k: self.how if k == "browser.keep_way" else opt(k)
        desk.access.trial = False
        return desk

    def test_he_says_it_in_the_chat(self):
        desk = self.went()
        said = browse._run(desk.access, {"op": "keep"})
        self.assertIn("Kept: on newegg.com", said)
        self.assertEqual(site_own.of(self.base, "newegg.com")["flow"], "On newegg.com")      # chosen for the website already
        with self.assertRaises(ValueError):
            browse._run(desk.access, {"op": "keep", "url": "ebay.com"})

    def test_it_is_offered_once_or_kept_by_itself(self):
        desk = self.went()
        got = keep_way.after(desk.access, desk.log.run)
        self.assertEqual((got["site"], got["kept"]), ("newegg.com", ""))
        self.how = "no"
        self.assertIsNone(keep_way.after(desk.access, desk.log.run))
        self.how = "ask"
        keep_way.no(self.base, "newegg.com")
        self.assertIsNone(keep_way.after(desk.access, desk.log.run))
        self.how = "auto"
        self.assertEqual(keep_way.after(desk.access, desk.log.run)["kept"], "On newegg.com")
        self.assertIsNone(keep_way.after(desk.access, desk.log.run))      # there is one now: it is not written over

    def test_too_little_to_keep(self):
        desk = self.went(2)
        self.assertIsNone(keep_way.after(desk.access, desk.log.run))


del test_activity                                     # its own tests run there
if __name__ == "__main__":
    unittest.main()
