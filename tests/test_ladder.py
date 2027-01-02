"""core/ladder.py: tools, then the browser, then Natural; and what worked on a website is remembered."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import bridge, browse, hands, ladder, manner, options, site_own, site_rules, ways
from core.policy import NotRun


class Ladder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "config").mkdir()
        self.set = {"browser.on": True}
        usual = options.Options({})
        self.access = NS(base=self.base, chat_id="l", modes={"web": "allow", "input": "ask"}, opt=lambda k: self.set.get(k, usual(k)))
        for d in (ladder._told, ladder._trouble):
            d.clear()
        self.page = "https://shop.example.com/a"
        browse._tabs[browse._key(self.access)] = NS(url=lambda: self.page, run=lambda op, *a: True, picture=lambda: b"jpg", described=1)
        self.addCleanup(browse._tabs.clear)
        connected = mock.patch.object(bridge, "state", lambda base: "there")
        connected.start()
        self.addCleanup(connected.stop)

    def after(self, name, said, failed, **args):
        return ladder.after(self.access, name, args, said, failed)

    def test_the_next_way_is_named(self):
        self.assertIn("op open with https://shop.example.com/a", self.after("web_fetch", "HTTP 403", True, url=self.page))
        self.assertEqual(self.after("web_fetch", "this page asks whether a human is there. Leave it", True, url="https://c.example.net/"), "")      # no way around that
        self.assertEqual(self.after("web_fetch", "HTTP 403", True, url=self.page), "")      # said once, not at every try
        self.assertIn("computer", self.after("browser", "It is grey.", True, op="click"))
        self.assertIn("op look", self.after("run_command", "failed", True, command="curl http://localhost:3000/"))
        self.assertEqual(self.after("run_command", "failed", True, command="npm run build"), "")
        self.assertEqual(self.after("web_fetch", "A fine page. " * 200, False, url="https://a.example.org"), "")

    def test_only_as_far_as_he_set_it(self):
        self.access.settings = NS(load=lambda: {"agent": {"web.ladder": "stop"}})      # what he had set before 0.34 stays
        self.assertEqual(self.after("web_fetch", "HTTP 403", True, url=self.page), "")
        self.access.settings = None
        self.access.ways_said = {"read": ["tools", "browser"], "press": ["browser"]}
        self.assertTrue(self.after("web_fetch", "HTTP 403", True, url=self.page))
        self.assertEqual(self.after("browser", "It is grey.", True, op="click"), "")
        self.set["browser.on"] = False
        self.assertEqual(self.after("web_fetch", "HTTP 403", True, url="https://b.example.com"), "")

    def test_what_worked_is_remembered(self):
        self.after("web_fetch", "HTTP 403", True, url=self.page)
        self.after("browser", "text " * 300, False, op="open")
        self.assertEqual(ladder.way_of(self.base, "shop.example.com")["way"], "browser")
        self.assertEqual(ladder.before(self.access, "web_fetch", {"url": self.page}), "")      # the tool goes there by itself now (tests/test_reading.py)
        self.assertEqual(ladder.before(self.access, "web_fetch", {"url": "https://other.example.org"}), "")
        self.after("browser", "It is grey.", True, op="click")
        self.after("computer", "Click on Button.", False, op="click")
        self.assertEqual(ladder.way_of(self.base, site_rules.host(self.page))["way"], "human")      # for this part; the rest of the website goes on as before (tests/test_site_places.py)
        self.assertEqual(ladder.way_of(self.base, "shop.example.com")["way"], "browser")
        self.assertEqual(manner.here(self.access, host=site_rules.host(self.page), browser=True).way, "human")
        with mock.patch.object(time, "time", return_value=time.time() + 40 * 86400):      # a month later: looked at anew
            self.assertEqual(ladder.way_of(self.base, "shop.example.com"), {})

    def test_nothing_is_learned_without_a_failure(self):
        self.after("browser", "text " * 300, False, op="open")
        self.after("computer", "Click.", False, op="click")
        self.assertEqual(ladder.known(self.base), {})

    def test_his_word_stands(self):
        ladder.put(self.base, "https://shop.example.com/x", "tools", "", True)
        self.after("web_fetch", "HTTP 403", True, url=self.page)
        self.after("browser", "text " * 300, False, op="open")
        self.assertEqual(ladder.way_of(self.base, "shop.example.com")["way"], "tools")
        ladder.put(self.base, "shop.example.com", "", "", True)
        self.assertEqual(ladder.known(self.base), {})

    def test_look_shows_what_he_sees(self):
        tab = browse._tabs[browse._key(self.access)]
        self.set["browser.sight"] = "words"           # the picture itself: tests/test_page_sight.py
        with mock.patch.object(browse, "here", lambda a, t: "x"), mock.patch.object(hands, "look_at", lambda p, q, k, w: {"answer": f"A shop with {k}."}):
            self.assertIn("A shop with jpeg.", browse._seen(self.access, tab, "What is there?"))
            tab.run = lambda op, *a: False            # a password stands there to be read
            with self.assertRaises(NotRun):
                browse._seen(self.access, tab)

    # ---------- what is set or known for one program, and his words for one job ----------
    def test_a_program_first_by_command_then_by_its_window(self):
        with mock.patch.object(ladder, "_program", lambda a, args: "photoshop"):
            self.assertEqual(ladder.before(self.access, "computer", {"op": "click", "on": "3"}), "")
            ways.learn(self.base, "program photoshop", "command", "", True)
            self.assertIn("the user set what works: tool run_command", ladder.before(self.access, "computer", {"op": "click", "on": "3"}))
            self.assertEqual(ladder.before(self.access, "computer", {"op": "click", "on": "3"}), "")      # the model may have its reason
            ways.learn(self.base, "program photoshop", "window", "found out")
            self.assertEqual(ways.learned(self.base)["program photoshop"]["way"], "command")      # what he said stays
            ways.learn(self.base, "program photoshop", "")
            self.access.ways_said = {"program": ["command", "window"]}
            self.assertIn("tool computer in the window of photoshop", self.after_command())
            self.after("computer", "Clicked.", False, op="click")
            self.assertEqual(ways.learned(self.base)["program photoshop"]["way"], "window")
            self.access.ways_said = None
            self.assertEqual([r["way"] for r in ways.rows(self.access, "program", "photoshop")[0]], ["window", "command", "human"])
            self.assertIn("this worked: tool computer", ladder.before(self.access, "run_command", {"command": "photoshop.exe --resize y.png"}))

    def after_command(self):
        with mock.patch.object(ladder, "_named", lambda a, c: "photoshop"):
            return self.after("run_command", "no such option", True, command="photoshop.exe --resize x.png")

    def test_a_way_his_words_leave_out_is_held_back(self):
        self.access.ways_said = {"read": ["tools"]}
        self.assertIn("switched this way off in this chat or job flow", ladder.before(self.access, "browser", {"op": "open", "url": self.page}))
        self.assertEqual(ladder.before(self.access, "web_fetch", {"url": self.page}), "")
        with self.assertRaises(ValueError):
            ways.learn(self.base, "program photoshop", "tools", "", True)

    def test_what_stood_on_the_page_ways_moves_over(self):
        row = lambda *w: [{"way": x, "on": True} for x in w]      # noqa: E731
        (self.base / "config" / "ways.json").write_text(json.dumps({"program photoshop": {"program": row("window", "command")}, "program paint": {"program": row("command", "window")},
                                                                    "site a.example.com": {"read": [*row("tools", "browser"), {"way": "own", "on": True, "text": "use the list"}]}}))
        self.assertEqual(ways.move(self.base), [])
        self.assertEqual({k: (v["way"], v["his"]) for k, v in ways.learned(self.base).items()}, {"program photoshop": ("window", True)})
        self.assertEqual(ladder.way_of(self.base, "a.example.com")["way"], "tools")
        self.assertEqual(site_own.load(self.base)["a.example.com"]["note"], "use the list")

    def test_a_way_that_is_not_there_is_not_offered(self):
        self.set["browser.on"] = False
        self.assertEqual([r["way"] for r in ways.order(self.access, "read", host="a.example.com")], ["tools"])
        self.access.modes = {"web": "allow", "input": "off"}
        self.assertEqual([r["way"] for r in ways.order(self.access, "program", "notepad")], ["command"])

    def test_his_words_or_the_job_flow_say_it_for_one_job(self):
        self.assertEqual(ways.said(self.base, "Do the invoices.\nWays for programs: window, then command\n- Ways: browser, natural"), {"program": ["window", "command"], "read": ["browser", "human"], "press": ["browser", "human"]})
        self.assertEqual(ways.said(self.base, "there are many ways: some are good"), {})
        self.access.ways_said = {"read": ["browser"]}
        self.assertEqual([r["way"] for r in ways.order(self.access, "read", host="shop.example.com")], ["browser"])


if __name__ == "__main__":
    unittest.main()
