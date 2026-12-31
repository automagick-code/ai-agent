"""Timed jobs as he reads them (core/job_form.py), what they found (core/job_results.py), and that the model knows what it may not do (core/may_say.py). His Hardware Deal Tracker of 12-29 stood there three times."""
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import activity_rules, bridge, chat_folder, job_form, job_results, may_say, reach, timers
from core.reach import outbox

os.environ["LOCAL_AGENT_QUIET"] = "1"
NOW = datetime(2026, 12, 30, 7, 0)
TEXT = "Hardware Deal Tracker scheduled run ({} Pacific): follow workflows/hardware-deals.md \u2014 the worker reads each site. If there is a standout, send him one line on his phone."
ANSWER = """I read two sites.

RESULT: found
SHORT: One RTX 5070 is 28% under the average.
ITEM: RTX 5070, used | $389 | https://www.ebay.com/itm/1?x=2 | 28% under the average of $540
ITEM: RTX 5070 Ti | $610 | https://newegg.com/p/2 | new low"""


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def add(self, **a):
        return timers.add(self.base, {"what": "look", "do": "work", "every": "days", "time": "08:00", **a}, "c1", a.pop("folder", ""))

    def row(self, id_):
        return next(r for r in timers.rows(self.base) if r["id"] == id_)


class Times(Base):
    def test_one_job_three_times_a_day(self):
        e = timers.form({"what": "x", "every": "days", "times": "20:00, 7:00,13:00"})
        self.assertEqual(timers.says(e), "every day at 07:00, 13:00 and 20:00")
        t, out = NOW, []
        for _ in range(4):
            t = timers.upcoming(e, t)
            out.append(f"{t:%d %H:%M}")
        self.assertEqual(out, ["30 13:00", "30 20:00", "31 07:00", "31 13:00"])
        for bad in ({"every": "weeks"}, {"every": "days", "number": 3}):
            with self.assertRaises(ValueError):
                timers.form({"what": "x", "times": "07:00, 13:00", **bad})
        with self.assertRaises(ValueError):
            timers.form({"what": "x", "every": "days", "times": "7 pm"})

    def test_his_three_become_one(self):
        ids = [self.add(what=TEXT.format(t), time=t)["id"] for t in ("13:00", "20:00", "07:00")]
        self.add(what="Hardware Deal Tracker run-time verdict: count", time="21:00")
        self.assertEqual(job_form.twins(timers.rows(self.base)), [ids])
        one = timers.join(self.base, ids)
        self.assertEqual((one["times"], len(timers.rows(self.base))), (["07:00", "13:00", "20:00"], 2))
        self.assertNotIn("Pacific", one["what"])
        self.assertEqual(job_form.name(one), "Hardware Deal Tracker scheduled run")
        self.assertEqual(job_form.twins(timers.rows(self.base)), [])
        self.assertEqual(self.row(ids[0])["next"], min(self.row(ids[0])["next"], timers.upcoming(one, datetime.now()).timestamp()))

    def test_the_model_makes_no_second_entry_for_the_same_job(self):
        timers.tool(self.base, {"op": "add", "what": "check prices (07:00)", "every": "days", "time": "07:00"}, "c1", "C:\\p")
        with self.assertRaises(ValueError) as e:
            timers.tool(self.base, {"op": "add", "what": "check prices (13:00)", "every": "days", "time": "13:00"}, "c1", "C:\\p")
        self.assertIn("op change, id 1", str(e.exception))
        self.assertIn("07:00 and 13:00", timers.tool(self.base, {"op": "change", "id": 1, "times": ["07:00", "13:00"]}, "c1", "C:\\p"))
        self.assertIn("why it is not part of them", timers.tool(self.base, {"op": "add", "what": "something else", "every": "days"}, "c1", "C:\\p"))


class Results(Base):
    def ring(self, e, answer=ANSWER, on=True):
        sent, told = [], []

        def work(chat, message):
            told.append(message)
            if isinstance(answer, Exception):
                raise answer
            return answer
        with mock.patch.object(reach, "on", lambda: on), mock.patch.object(outbox, "put", lambda b, text, title="", **k: sent.append(text)):
            timers.ring(self.base, e, work)
        return sent, told

    def test_what_it_found_stands_in_one_place_and_goes_to_his_phone_short(self):
        e = self.add(phone_when="found", name="Deals", fields=[{"name": "Look for", "value": "RTX 5070"}])
        sent, told = self.ring(e)
        self.assertIn("- Look for: RTX 5070", told[0])
        self.assertIn("do not use the tool phone", told[0])
        r = job_results.listing(self.base)[0]
        self.assertEqual((r["found"], r["sent"], r["items"][0]["price"], r["items"][0]["link"]), (True, True, "$389", "https://www.ebay.com/itm/1?x=2"))
        self.assertEqual(len(sent), 1)
        self.assertIn("28% under", sent[0])
        self.assertNotIn("RESULT", sent[0] + timers.news(self.base)[0]["text"])
        self.assertNotIn("I read two sites", sent[0])
        self.assertEqual(job_results.fresh(self.base), 1)
        job_results.seen(self.base)
        self.assertEqual(job_results.fresh(self.base), 0)

    def test_when_his_phone_hears_of_it(self):
        nothing = "RESULT: nothing\nSHORT: No good buy today."
        for when, answer, n in (("found", nothing, 0), ("always", nothing, 1), ("never", ANSWER, 0), ("found", "no such lines at all", 0), ("found", ValueError("no model"), 1)):
            self.assertEqual(len(self.ring(self.add(phone_when=when), answer)[0]), n, (when, answer))
        self.assertEqual(len(self.ring({**self.add(phone_when="never"), "phone": True}, nothing)[0]), 1)      # started from his phone
        self.assertIsNone(job_results.read("Three new things.")["found"])
        self.assertEqual(job_form.phone({"phone": True}), "always")                  # as it was set before
        self.assertTrue(job_form.asks_phone({"do": "work", "what": TEXT}))

    def test_one_job_starts_another(self):
        b = self.add(name="Letter")
        a = self.add(name="Deals", next_job=b["id"], next_when="found")
        _sent, told = self.ring(a)
        self.assertEqual(len(told), 2)
        self.assertIn("The job before this one has just ended", told[1])
        self.assertIn("$389", told[1])
        self.assertEqual(len(self.ring(a, "RESULT: nothing\nSHORT: no")[1]), 1)
        with self.assertRaises(ValueError):
            timers.edit(self.base, b["id"], {"next_job": a["id"]})

    def test_used_again_with_files_of_its_own(self):
        root = self.base / "Deals"
        (root / "workflows").mkdir(parents=True)
        (root / "track.py").write_text("x = 1")
        (root / "workflows" / "d.md").write_text("# steps")
        (root / "prices.csv").write_text("a")
        e = timers.add(self.base, {"what": "deals", "every": "days", "fields": [{"name": "Look for", "value": "GPU"}]}, "c1", str(root))
        two = timers.again(self.base, e["id"], "Used monitors")
        self.assertEqual((two["on"], two["name"], two["folder"], two["fields"]), (False, "Used monitors", str(root), [{"name": "Look for", "value": "GPU"}]))
        self.assertEqual(sorted(p.name for p in Path(two["place"]).rglob("*") if p.is_file()), ["d.md", "track.py"])
        self.assertIn(two["place"], timers.order(two))

    def test_the_explanation_leaves_his_own_words(self):
        got = job_form.explain(lambda q, shape, system: {"name": "Deal tracker", "about": "Looks for good prices.", "fields": [{"name": "Look for", "value": "RTX"}, {"name": "Look for", "value": "x"}, {"name": "", "value": "y"}]}, {"what": "x"})
        self.assertEqual(got["fields"], [{"name": "Look for", "value": "RTX"}])


class Knows(Base):
    @mock.patch.object(bridge, "state", lambda base: "there")
    def test_what_it_may_not_do_is_said_before(self):
        a = NS(opt={"do.install": "no", "do.packages": "ask", "do.send": "later", "browser.on": True}.get, modes={}, base=self.base)
        self.assertIn("install or uninstall programs", may_say.chat(a))
        self.assertNotIn("libraries", may_say.chat(a))
        self.assertIn("refused: add or remove code libraries", may_say.timed(a))
        self.assertEqual(may_say.chat(NS(opt={"browser.on": True}.get, modes={}, base=self.base)), "")

    def test_what_is_red_is_his_choice(self):
        row = {"codes": [{"code": "send"}], "files": {}, "base": 1, "here": False, "planned": True, "allowed": ""}
        level = lambda: activity_rules.level(row, [], set(), activity_rules.chosen(self.base))[0]      # noqa: E731
        self.assertEqual(level(), activity_rules.LOOK)
        for how, want in (("unasked", activity_rules.KNOW), ("never", activity_rules.KNOW), ("", activity_rules.LOOK)):
            activity_rules.choose(self.base, "send", how)
            self.assertEqual(level(), want, how)
        self.assertEqual(activity_rules.level({**row, "codes": [{"code": "timer"}], "planned": False}, [], set())[0], activity_rules.KNOW)

    def test_an_empty_chat_folder_goes_and_comes_back(self):
        folder = self.base / "Projects" / "chat"
        with mock.patch.object(chat_folder, "of", lambda b, c: {"project": 1, "folder": str(folder)}):
            chat_folder.ready(self.base, "7")
            self.assertTrue((folder / chat_folder.HELPERS).is_dir())
            chat_folder.sweep(self.base, "7")
            self.assertFalse(folder.exists())
            chat_folder.ready(self.base, "7")
            (folder / "a.txt").write_text("x")
            chat_folder.sweep(self.base, "7")
            self.assertTrue((folder / "a.txt").is_file())


if __name__ == "__main__":
    unittest.main()
