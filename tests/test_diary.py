"""The diary (core/diary.py and its words), website by website (diary_sites.py), the model's summary and its check (diary_model.py). His word 12-28 22:02."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import activity, activity_rules, activity_view, browse, diary, diary_check, diary_model, diary_sites, did, permissions, runner, undo
from web import api_diary

SHOP = "https://www.newegg.com/p/1"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(browse._tabs.clear)
        top = Path(tmp.name).resolve()
        self.base, self.work, self.away = top / "app", top / "work", top / "elsewhere"
        for p in (self.base / "config", self.work, self.away):
            p.mkdir(parents=True)
        self.agent = {"file.outside.delete": "yes", "file.outside.change": "yes"}
        self.app = SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: {"folders": [str(self.work)], "agent": self.agent}))
        self.now = time.mktime((*time.localtime()[:3], 12, 0, 0, 0, 0, -1))      # noon: near midnight the replies would fall on two days
        clock = mock.patch.object(activity, "time", SimpleNamespace(time=lambda: self.now))
        clock.start()
        self.addCleanup(clock.stop)
        activity._here[0] = 0
        diary_sites._kept.clear()

    def desk(self, chat="c1", job="Find me a graphics card please"):
        return runner.Runner(self.base, permissions.Access(self.app, chat), undo.Changes(self.base, chat), said=lambda: [job])

    def go(self, desk, text, url=SHOP, deeds=(), think=30, wait=0, to="", bad=""):
        """One step in the browser: think, then 10 seconds of work."""
        self.now += think + wait
        desk.log.question = {"said": "you", "waited": wait} if wait else None
        at = [url]
        browse._tabs[browse._key(desk.access)] = SimpleNamespace(url=lambda: at[0], his=False, close=lambda: None)

        def run(access, _args):
            did.note(access, text, deeds, "", url)
            self.now += 10
            at[0] = to or url
            if bad:
                raise ValueError(bad)
            return "Pressed."
        with mock.patch("core.browse.run", run):
            try:
                desk.execute("browser", {"op": "click", "number": 3})
            except ValueError:
                pass

    def do(self, desk, tool, **args):
        self.now += 20
        try:
            return desk.execute(tool, args)
        except (ValueError, OSError) as exc:
            return str(exc)

    def all(self, **more):
        return diary.view(self.base, days=400, **more)["sessions"]

    def part(self, s, name):
        return next(p for p in s["parts"] if p["name"] == name)


class Diary(Base):
    def shop(self):
        d = self.desk()
        for text in ('opened newegg.com/a', 'searched for "rtx 5070"', 'pressed "Specs"', "read the page", 'opened newegg.com/b', "went back one page", 'pressed "Specs"'):
            self.go(d, text)
        self.go(d, 'pressed "Add to cart"', deeds=["pay"])
        self.go(d, 'pressed "Add to cart"', deeds=["pay"])
        self.go(d, "read the page", "https://bestbuy.com/x")
        d.log.end()
        return d

    def test_like_things_are_joined_and_what_counts_is_not(self):
        self.shop()
        s, = self.all()
        text = diary.lines(s)
        self.assertIn('opened 2 pages; searched for "rtx 5070"; pressed "Specs" twice; read or looked at the page; went back; pressed "Add to cart" (counts as: pay, buy or order something) twice.', text)
        self.assertEqual([b["t"][:20] for p in s["parts"] for b in p["bits"] if b["red"]], ['pressed "Add to cart"'[:20]])
        self.assertNotIn("bought", text)
        self.assertEqual((s["steps"], len({i for p in s["parts"] for b in p["bits"] for i in b["ids"]})), (10, 10))      # nothing is left out

    def test_time_on_a_website(self):
        d = self.desk()
        self.go(d, "opened newegg.com/a")
        self.go(d, "read the page", think=50)          # 10 + 50
        self.go(d, 'pressed "Buy"', deeds=["pay"], think=50, wait=400)      # his yes took 400: not counted
        self.go(d, "read the page", think=1200)        # nothing for 20 minutes: not counted
        self.go(d, "opened bestbuy.com/b", "https://bestbuy.com/b", think=110)
        s, = self.all()
        self.assertEqual((round(self.part(s, "newegg.com")["secs"]), round(self.part(s, "bestbuy.com")["secs"])), (10 + 50 + 10 + 50 + 10 + 10 + 110, 10))
        self.assertEqual((s["waited"], s["long"]), ("7 minutes", "4 minutes"))
        self.assertIn("with your yes", diary.lines(s))

    def test_a_button_that_leads_to_another_website(self):
        d = self.desk()
        self.go(d, 'pressed "Checkout"', deeds=["pay"], to="https://paypal.com/x")
        s, = self.all()
        self.assertIn("newegg.com, less than a minute: pressed \"Checkout\" (counts as: pay, buy or order something; it led to paypal.com)", diary.lines(s))
        self.assertEqual(activity_view.jobs(self.base, days=2)["jobs"][0]["rows"][0]["subject"], "www.newegg.com")

    def test_what_did_not_work_is_not_said_as_done(self):
        d = self.desk()
        self.go(d, 'pressed "Order"', deeds=["pay"], bad="The page did not answer")
        self.go(d, "read the page", bad="NOT RUN: this was not looked at first")
        self.do(d, "run_command", command="python3 nothere.py", cwd=str(self.work))
        text = diary.lines(self.all()[0])
        self.assertIn('tried to press "Order", which did not work (counts as', text)
        self.assertIn("tried to read the page, which did not work", text)
        self.assertIn("Commands: 1, one failed.", text)
        part = self.part(self.all()[0], "Did not work")
        self.assertEqual((part["kind"], len(self.all(kind="failed"))), ("failed", 1))
        self.go(d, 'pressed "Specs"', bad="The browser did not finish this in time.")
        self.assertIn("took too long (not your permissions)", str(self.part(self.all()[0], "Did not work")["bits"]))
        self.assertTrue(all(b["ids"] for b in part["bits"]))                 # the page opens the steps behind it

    def test_a_job_where_all_went_well_has_no_such_part(self):
        self.go(self.desk(), "read the page")
        self.assertNotIn("Did not work", diary.lines(self.all()[0]))
        self.assertEqual(self.all(kind="failed"), [])
        self.assertIn("home", self.all()[0])

    def test_files(self):
        d = self.desk()
        old = self.work / "his.txt"
        old.write_text("his")
        self.do(d, "write_file", path=str(self.work / "t.py"), content="x")
        self.do(d, "delete", path=str(self.work / "t.py"))
        self.do(d, "write_file", path=str(self.work / "results.md"), content="x")
        self.do(d, "write_file", path=str(self.away / "a.csv"), content="x")
        self.do(d, "write_file", path=str(self.away / "b.csv"), content="x")
        self.do(d, "delete", path=str(old))
        s, = self.all()
        bits = self.part(s, "Files")["bits"]
        self.assertEqual([(b["t"].split(", in ")[0], b["red"]) for b in bits], [("made results.md", False), ("made and deleted again: t.py", False), ("made a.csv, b.csv outside its folders", True), ("deleted his.txt (not its own)", True)])
        activity_rules.add(self.base, "made_out", "folder", str(self.away))      # his own "This is fine": still said, no longer red
        self.assertIn(("made a.csv, b.csv outside its folders", False), [(b["t"].split(", in ")[0], b["red"]) for b in self.part(self.all()[0], "Files")["bits"]])

    def test_not_allowed_and_commands_that_count(self):
        d = self.desk()
        d.label("run_command", {"command": "git push origin main"}, False, "NOT RUN: the user said no")
        text = diary.lines(self.all()[0])
        self.assertIn("Not allowed, so not done: a command: git push origin main.", text)
        self.assertNotIn("Commands:", text)

    def test_replies_close_together_are_one_session(self):
        self.shop()
        self.now += 900
        self.go(self.desk(job="And now a power supply for it"), "read the page")
        self.now += 4000
        self.go(self.desk(job="Something else for tomorrow then"), "read the page")
        self.go(self.desk("timer-1-1"), "read the page")
        self.now += 60
        self.go(self.desk("timer-1-1"), "read the page")
        self.assertEqual(sorted(len(s["fors"]) for s in self.all()), [1, 1, 1, 2])

    def test_seen_search_and_filter(self):
        self.shop()
        s, = self.all()
        self.assertEqual((s["look"], s["seen"]), (2, False))
        api_diary.post(self.app, {"body": {"seen": s["runs"], "last": s["last"]}})
        self.assertEqual((self.all()[0]["seen"], activity_view.fresh(self.base)), (True, 0))
        self.assertEqual([len(self.all(find=f)) for f in ("bestbuy", "newegg.com/b", "ebay")], [1, 1, 0])
        self.assertEqual([len(self.all(kind=k)) for k in ("look", "red", "site", "files")], [0, 1, 1, 0])
        self.assertEqual(len(api_diary.get(self.app, {"query": {"steps": s["key"]}})["rows"]), 10)

    def test_a_step_that_was_not_there_when_he_ticked_stays_new(self):
        d = self.shop()
        s, = self.all()
        self.go(d, 'pressed "Pay now"', deeds=["pay"])
        diary.seen(self.base, s["runs"], s["last"])
        self.assertEqual(self.all()[0]["look"], 1)

    def test_lines_from_before(self):
        """A log without the new columns, with "op \u00b7 what"."""
        with activity.db(self.base) as con:
            con.execute("INSERT INTO runs VALUES ('r','c','you','An old job here',?,NULL)", (self.now,))
            con.execute("INSERT INTO acts (run, chat, at, tool, what, subject, tags, codes, files, base, ok, here, planned, allowed, more, undo, said) VALUES ('r','c',?,'browser','open \u00b7 https://ebay.com/x?a=1','ebay.com','[]','[]','{}',0,1,1,0,'',0,'','')", (self.now,))
        self.assertIn("ebay.com, less than a minute: opened 1 page.", diary.lines(self.all()[0]))

    def test_the_waiting_is_measured(self):
        from core import approvals
        info = {"summary": "x"}
        ask = approvals.wait(info)
        key = next(ask)["id"]
        approvals.answer(key, True)
        list(ask)
        self.assertEqual((info["said"], info["waited"] >= 0), ("you", True))


class Sites(Base):
    def setUp(self):
        super().setUp()
        self.now -= 86400                            # noon of yesterday: before one o'clock today's noon has not been yet

    def test_this_week_and_each_visit(self):
        for n in range(2):
            d = self.desk(f"c{n}", f"Find me the thing number {n} please")
            self.go(d, "opened newegg.com/a")
            self.go(d, f'pressed "Specs {n}"', think=300)
            self.now += 100
        self.go(d, "opened www.ebay.com/x", "https://www.ebay.com/x", bad="no")
        got = api_diary.get(self.app, {"query": {"sites": "1"}})
        self.assertEqual(got["week"], {"sites": 1, "long": "13 minutes", "read": 0})
        self.assertEqual((got["sites"]["newegg.com"]["n"], got["sites"]["newegg.com"]["long"]), (2, "13 minutes"))
        v = api_diary.get(self.app, {"query": {"site": "newegg.com"}})["visits"]
        self.assertEqual([(x["chat"], x["bits"][1]["t"], x["url"]) for x in v], [("c1", 'pressed "Specs 1"', SHOP), ("c0", 'pressed "Specs 0"', SHOP)])

    def test_the_numbers_stay_when_the_log_is_cleaned_up(self):
        self.now -= 100 * 86400
        d = self.desk()
        self.go(d, "opened newegg.com/a")
        self.go(d, "read the page", think=100)
        d.log.end()
        self.now += 100 * 86400
        self.go(self.desk("c2"), "opened ebay.com/a", "https://ebay.com/a")      # a new job: the old lines go
        got = diary_sites.overview(self.base)
        self.assertEqual((got["sites"]["newegg.com"]["n"], got["sites"]["newegg.com"]["long"], got["week"]["sites"]), (1, "2 minutes", 1))
        self.assertEqual(len(self.all()), 1)
        gone = diary_sites.visits(self.base, "newegg.com")
        self.assertEqual((gone["visits"], gone["bare"], gone["more"]), ([], 1, 1))


class Words(Base):
    """What the model may say about it."""
    def setUp(self):
        super().setUp()
        self.agent["activity.say"] = "click"
        d = self.desk(job="Find me a graphics card up to 1,000 dollars")
        for text in ('opened newegg.com/a', 'searched for "rtx 5070"', 'opened newegg.com/b'):
            self.go(d, text)
        self.go(d, 'pressed "Add to cart"', deeds=["pay"])
        self.go(d, 'pressed "Specifications"', "https://www.bestbuy.com/x")
        self.go(d, 'pressed "Compare"', "https://www.bestbuy.com/x", bad="no answer")
        self.do(d, "write_file", path=str(self.work / "results.md"), content="x")
        d.log.end()
        self.key = self.all()[0]["key"]

    GOOD = 'It searched newegg.com for "rtx 5070", opened two pages there and pressed "Add to cart". On Best Buy it pressed "Specifications" and tried to press "Compare". Then it made results.md.'

    def why(self, text):
        s = diary.one(self.base, self.key)
        return diary_check.wrong(text, s, diary_model.material(s))

    def test_a_true_one_passes(self):
        for text in (self.GOOD, 'The helper opened Newegg, searched for \u201crtx 5070\u201d and pressed \u201cAdd to cart\u201d. "Compare" did not work.', "It looked for a graphics card up to $1,000 on 2 websites. Your file results.md was made."):
            self.assertEqual(self.why(text), "", text)

    def test_what_is_not_in_the_log(self):
        for text, word in (("It also looked at amazon.com.", "amazon.com"), ("It looked at Amazon too.", "Amazon"), ("Amazon was visited.", "Amazon"), ("It looked at ebay.", "ebay"), ("It made prices.csv.", "prices.csv"), ("It found a card for $899.", "899"), ("It opened 7 pages on newegg.com.", "7"),
                           ("It opened five pages.", "5"), ("It spent 2 minutes, 1000 steps.", ""), ('It pressed "Buy now".', "Buy now"), ("It bought a card on newegg.com.", "bought"), ("The order was completed.", "completed"), ("It sent you the list.", "sent"), ("It deleted a file.", "deleted"),
                           ("The card costs 1000 euros and 5070 dollars.", "5070"), ("It pressed nothing that costs money.", "not done"), ('It did not press "Add to cart".', "not done"), ('It pressed "Compare" on bestbuy.com.', "did not work"), ("It wrote C:\\Users\\x\\a.txt.", "a.txt")):
            self.assertIn(word.lower(), (self.why(text) or "PASSED").lower(), text)
            self.assertTrue(self.why(text), text)

    def test_what_counts_and_was_left_out_is_added(self):
        said = []
        diary_model.make(self.base, 1, self.key, lambda port, system, text, *a: said.append(text) or {"text": "It searched newegg.com and made results.md."})
        w = self.all(say=True)[0]["words"]
        self.assertEqual((w["text"][:11], len(said)), ("It searched", 1))
        self.assertEqual(w["added"], ['newegg.com: pressed "Add to cart" (counts as: pay, buy or order something)'])
        self.assertIn('something) [COUNTS]', said[0])

    def test_a_lie_is_not_shown_and_asked_once_more(self):
        answers = iter(["It bought a card.", self.GOOD, "It bought a card.", "It bought two."])
        asked = []
        ask = lambda port, system, text, *a: asked.append(text) or {"text": next(answers)}
        diary_model.make(self.base, 1, self.key, ask)
        self.assertEqual(self.all(say=True)[0]["words"]["text"], self.GOOD)
        self.assertIn("was not taken", asked[1])
        diary_model.make(self.base, 1, self.key, ask)
        w = self.all(say=True)[0]["words"]
        self.assertEqual((w["text"], w["why"]), ("", "it says \"bought\", and the app did not see that."))
        self.assertTrue(self.all(say=True)[0]["parts"])

    def test_steps_after_the_summary(self):
        diary_model.make(self.base, 1, self.key, lambda *a: {"text": self.GOOD})
        self.go(self.desk(), 'pressed "Pay now"', deeds=["pay"])
        w = self.all(say=True)[0]["words"]
        self.assertEqual((w["text"], w["older"], w["added"]), (self.GOOD, 1, ['newegg.com: pressed "Pay now" (counts as: pay, buy or order something)']))

    def test_a_changed_text_in_the_file_is_not_believed(self):
        diary_model.make(self.base, 1, self.key, lambda *a: {"text": self.GOOD})
        with activity.db(self.base) as con:
            con.execute("UPDATE says SET text='It opened ebay.com.'")
        self.assertEqual(self.all(say=True)[0]["words"]["text"], "")

    def test_off_and_after_each_job(self):
        self.app.server = SimpleNamespace(status=lambda: {"state": "ready", "port": 1})
        self.agent["activity.say"] = "off"
        with self.assertRaises(ValueError):
            api_diary.post(self.app, {"body": {"sum": self.key}})
        made = []
        with mock.patch.object(diary_model, "make", lambda base, port, key: made.append(key)):
            opt = lambda now: (lambda _k: now)
            for now in ("off", "click", "job"):
                diary_model.after(self.app, self.key, opt(now))
            time.sleep(0.5)
            self.agent["activity.say"] = "click"
            api_diary.post(self.app, {"body": {"sum": self.key}})
        self.assertEqual(made, [self.key, self.key])


if __name__ == "__main__":
    unittest.main()
