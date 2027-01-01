"""What is running: seen by him, stopped by him, and never held up by his own mouse (12-31 20:28; core/turns.py, web/api_working.py, hands.py)."""
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import agent_web, behind, hands, page_shell, reqlog, timers, timers_owed, turns
from core.policy import NotRun
from web import api, api_control, api_timers, api_working  # noqa: F401 (api first)
from tests.test_hands import Fake


class Turns(unittest.TestCase):
    def setUp(self):
        self.assertEqual(turns.working(), [])
        self.addCleanup(lambda: (turns._line.clear(), turns._all.clear()))

    def test_all_that_runs_is_seen(self):
        go = threading.Event()

        def work():
            yield {"type": "status", "text": "Running web_fetch a.test"}
            go.wait(5)
            yield {"type": "content", "text": "x"}
        one, two = turns.take("c1", "first words", work), turns.take("timer-7-1", "its order", work)
        next(one)
        got = []
        t = threading.Thread(target=lambda: got.extend(two))
        t.start()
        time.sleep(.3)
        self.assertEqual([(r["chat"], r["state"], r["doing"][:12]) for r in turns.working()], [("c1", "works", "Running web_"), ("timer-7-1", "turn", "Waiting for ")])
        go.set()
        list(one)
        t.join(5)
        self.assertEqual((turns.working(), turns.line(), got[-1]["text"]), ([], [], "x"))

    def test_his_mouse_does_not_hold_up_the_others(self):
        seen = []

        def work():
            yield {"type": "status", "text": f"{turns.PC}. It goes on 15 seconds after your last input"}
            yield {"type": "status", "text": "Clicking"}
            yield {"type": "tool", "name": "computer"}
        for ev in turns.take("timer-7-1", "x", work):
            seen.append((ev["type"], turns.line(), turns.working()[0]["state"]))
        self.assertEqual(seen, [("status", [], "pc"), ("status", [], "pc"), ("tool", ["timer-7-1"], "works")])

    def test_stop(self):
        closed = []

        def work():
            try:
                for _ in range(1000):
                    yield {"type": "status", "text": "long"}
            finally:
                closed.append(1)
        run = turns.take("timer-7-1", "x", work)
        next(run)
        self.assertTrue(turns.stop("timer-7-1"))
        self.assertEqual([e["type"] for e in run], ["error"])
        self.assertEqual((closed, turns.line(), turns.working(), turns.stop("timer-7-1")), ([1], [], [], False))

    def test_the_page_is_told_its_name(self):
        app = NS(base=Path(tempfile.mkdtemp()))
        e = {"id": 7, "name": "Hardware Deal Tracker", "what": "long text", "do": "work"}

        def work():
            yield {"type": "status", "text": "a"}
        runs = [turns.take("timer-7-123", "The long order of the job", work), turns.take("c9", "his words", work)]
        next(runs[0])
        with mock.patch.object(timers, "rows", lambda base: [e]), mock.patch.object(reqlog.log, "items", lambda: [{"state": "running", "who": "Timed job"}, {"state": "completed", "who": "Chat"}]):
            got = api_working.get(app, {})
            self.assertEqual((got["rows"][0]["name"], got["rows"][0]["kind"], got["flying"], got["who"]), ("Hardware Deal Tracker", "timer", 1, ["Timed job"]))
            busy = api_control.restart(app, {"body": {"ask": True}})      # before a restart he is told which one
            self.assertEqual((busy["busy"], busy["who"][0]["name"]), (1, "Hardware Deal Tracker"))
            self.assertEqual(api_working.post(app, {"body": {"stop": "timer-7-123"}})["flying"], 1)
            with self.assertRaises(ValueError):
                api_working.post(app, {"body": {"stop": "nobody"}})
        for r in runs:
            r.close()


class Owed(unittest.TestCase):
    """12-31 20:34: the job of 8 PM never ran, and nothing said why."""
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.app = NS(base=self.base, ringing=False, resting=False, server=NS(status=lambda: {"state": self.model}))
        self.model, self.did = "ready", []
        timers_owed.here.update(why={}, skip=set())
        timers.add(self.base, {"what": "look for deals", "name": "Deals", "every": "days", "time": "20:00"}, now=datetime(2026, 1, 1, 12))
        timers.change(self.base, 1, now_=True)
        self.enterContext(mock.patch.object(timers, "toast", lambda *a: None))

    def work(self, chat, message):
        self.did.append(chat)
        return "RESULT: nothing\nSHORT: nothing new"

    def test_the_app_closes_while_it_waits(self):
        self.assertEqual(timers_owed.state(self.base)[0]["why"], "starts in a moment")
        timers.due(self.base)                         # taken; and the app is restarted
        self.assertEqual(timers.due(self.base), [])
        e = timers_owed.left(self.base)[0]
        self.assertEqual((e["name"], e["cut"]), ("Deals", False))
        timers.one(self.app, e, self.work, lambda say: None)
        self.assertEqual((len(self.did), timers_owed.left(self.base), timers_owed.state(self.base)), (1, [], []))

    def test_cut_off_twice_and_he_is_told(self):
        e = timers.due(self.base)[0]
        for _ in range(2):
            timers_owed.begin(self.base, e)
            left = timers_owed.left(self.base)
        self.assertEqual(left, [])
        self.assertIn("cut off twice", timers.news(self.base)[0]["text"])

    def test_it_says_what_it_waits_for_and_can_be_stopped(self):
        self.model, e, ready = "idle", timers.due(self.base)[0], api_timers._ready(self.app)
        with mock.patch.object(api_timers, "time", NS(monotonic=time.monotonic, sleep=lambda s: time.sleep(.02))):
            t = threading.Thread(target=timers.one, args=(self.app, e, self.work, ready))
            t.start()
            time.sleep(.2)
            row = api_working.rows(self.app)[0]
            self.assertEqual((row["name"], row["doing"], row["state"]), ("Deals", "waits: no model is loaded", "wait"))
            self.assertEqual(api_working.post(self.app, {"body": {"stop": "timer-1"}})["rows"], [])
            t.join(5)
        self.assertEqual((t.is_alive(), self.did, timers_owed.left(self.base)), (False, [], []))

    def test_no_model_for_long_is_told(self):
        def never(say):
            raise ValueError("no model was loaded and free for two hours.")
        timers.one(self.app, timers.due(self.base)[0], self.work, never)
        self.assertIn("It did not run: no model", timers.news(self.base)[0]["text"])

    def test_switched_off_meanwhile(self):
        timers.due(self.base)
        timers.change(self.base, 1, on=False)
        self.assertEqual(timers_owed.left(self.base), [])


class Mouse(unittest.TestCase):
    def test_a_timed_job_is_told_that_it_needs_no_mouse(self):
        desk, did = Fake(), []
        desk.idle = lambda: 2.0                       # he uses his PC
        self.addCleanup(hands._spared.clear)
        with mock.patch.object(hands, "_the_desk", lambda: desk), mock.patch.object(hands, "site", lambda a, args: self.site), mock.patch.object(hands.Hands, "do", lambda s, args: did.append(args["op"]) or "done"):
            access = NS(opt=lambda k: None)
            self.site = "shop.test"
            with self.assertRaisesRegex(NotRun, "tool browser, op look, scroll"):
                hands.tool({"op": "scroll"}, "timer-7-1", access=access)
            self.assertEqual(hands.tool({"op": "scroll"}, "timer-7-1", access=access), "done")      # it insists: then it waits for the mouse, as before
            self.assertEqual(hands.tool({"op": "scroll"}, "c1", access=access), "done")             # he is there and asked for it
            self.site = ""
            self.assertEqual(hands.tool({"op": "click"}, "timer-8-1", access=access), "done")       # another program: only the mouse can do it


class Reader(unittest.TestCase):
    HTML = "<body><p>" + "Words of the page. " * 40 + "</p><script>1</script></body>"

    def setUp(self):
        agent_web._heard.clear()
        self.addCleanup(agent_web._heard.clear)
        self.asked = []

    def read(self, data, html=HTML, fails=False, **args):
        def page(url, base, seconds=30):
            self.asked.append(url)
            if fails:
                raise ValueError("no browser")
            return html.replace("Words", "Better words"), {"rows": [{"url": "https://a.test/api", "text": '{"items": [{"name": "RTX 3060", "price": 120}, {"name": "RTX 4060", "price": 200}]}'}], "inside": []}
        with mock.patch.object(agent_web, "_get", lambda url: (html, "text/html")), mock.patch("core.headless_data.page", page):
            return agent_web.look_behind("https://a.test", args, True, data) if args else agent_web.fetch("https://a.test", True, data)

    def test_with_every_page(self):
        said = self.read("always")
        self.assertIn("1. https://a.test/api: items; longest list: items, 2", said)
        self.assertIn("Better words", said)
        self.assertIn('"price":120', self.read("always", text="3060"))
        self.assertIn("part 1 of 1", self.read("always", number=1))
        self.assertEqual(len(self.asked), 1)          # asked about it: not fetched again

    def test_his_choice_and_what_needs_no_browser(self):
        self.assertNotIn("DATA BEHIND", self.read("needed"))
        self.assertNotIn("DATA BEHIND", self.read("no"))
        self.assertNotIn("DATA BEHIND", self.read("always", html=self.HTML.replace("<script>1</script>", "")))      # no scripts, so it loads nothing
        self.assertEqual(self.asked, [])
        self.assertIn("DATA BEHIND", self.read("needed", html="<body><div id=root></div><script>1</script></body>"))

    def test_it_fails_and_the_text_stays(self):
        said = self.read("always", fails=True)
        self.assertIn("Words of the page", said)
        self.assertNotIn(page_shell.MARK, said)


if __name__ == "__main__":
    unittest.main()
