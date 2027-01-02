"""One tool reads a page, the app goes through the ways (core/reading.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import agent_web, bridge, browse, browse_gate, ladder, options, reading
from core.policy import NotRun

URL = "https://shop.test/list"
LONG = "<p>" + "Something worth reading stands here. " * 30 + "</p>"


class Tab:
    held, failed, his, id, behind, used = "", False, False, 3, None, 0

    def __init__(self, body, human=False):
        self.body, self.human = body, human

    def run(self, op, *a):
        return {"wall": {"human": self.human, "text": "check" if self.human else self.body}, "html": self.body}.get(op)

    def read(self):
        return {"text": ""}

    def url(self):
        return URL

    def document(self):
        return "d"


class Reading(unittest.TestCase):
    def setUp(self):
        self.base, self.asked, self.tab, self.quick, self.yes = Path(tempfile.mkdtemp()), [], Tab(LONG), agent_web_page, None
        self.access = NS(base=self.base, chat_id="c1", opt=options.Options({"agent": {"browser.on": True}}), modes={"web": "allow", "input": "ask", "run": "allow"}, settings=NS(load=lambda: {}), project_now=None)
        p = lambda *a: self.enterContext(mock.patch.object(*a))      # noqa: E731
        p(bridge, "there", lambda: True)
        p(bridge, "state", lambda base: "there")
        p(browse_gate, "gate", lambda access, args: self.yes)
        p(browse, "here", lambda access, tab: "shop.test")

        def run(access, args):
            self.asked.append(("browser", access.chat_id, getattr(access, "quick", False)))
            if isinstance(self.tab, Exception):
                raise self.tab
            browse._tabs[browse._key(access)] = self.tab
        p(browse, "run", run)

        def fetch(url, hidden, data):
            self.asked.append(("tools",))
            got = self.quick()
            agent_web.pages[url] = got
            return got
        p(agent_web, "fetch", fetch)
        self.addCleanup(browse._tabs.clear)

    def read(self):
        return reading.fetch(self.access, URL, True, "no")

    def test_his_browser_first_in_a_tab_of_its_own(self):
        self.assertIn("worth reading", self.read())
        self.assertEqual(self.asked, [("browser", "c1-reads", True)])
        self.assertEqual(self.access.chat_id, "c1")
        self.assertEqual(agent_web.pages[URL], LONG)      # offers_run.py looks there

    def test_it_is_closed(self):
        with mock.patch.object(bridge, "there", lambda: False):
            said = self.read()
        self.assertIn("quick text", said)
        self.assertNotIn("Tried first", said)
        self.assertEqual(self.asked, [("tools",)])
        self.assertEqual(ladder.way_of(self.base, "shop.test"), {})      # that says nothing about the website

    def test_it_was_closed_and_is_opened(self):
        with mock.patch.object(bridge, "there", lambda: False), mock.patch.object(reading.wake, "up", lambda access: ""):
            self.assertIn("worth reading", self.read())
        self.assertEqual(self.asked, [("browser", "c1-reads", True)])

    def test_the_next_way_by_itself_and_remembered(self):
        self.tab = bridge.Gone("the browser did not answer in time")
        said = self.read()
        self.assertIn("quick text", said)
        self.assertIn("Tried first, without success: the user's browser: the browser did not answer", said)
        self.assertEqual(ladder.way_of(self.base, "shop.test")["way"], "tools")
        self.asked.clear()
        self.read()
        self.assertEqual(self.asked, [("tools",)])     # the next time it begins there

    def test_a_website_that_needs_his_yes_is_read_quickly(self):
        self.yes = {"summary": "may I"}
        self.assertIn("quick text", self.read())

    def test_a_check_for_humans_ends_it(self):
        self.tab = Tab("", human=True)
        with self.assertRaisesRegex(ValueError, "human is there"):
            self.read()
        self.assertEqual(len(self.asked), 1)           # no other way is tried
        ladder.put(self.base, "shop.test", "tools", "", True)

        def robots():
            raise ValueError("this page only shows a check for robots, not its text.")
        self.quick = robots
        self.asked.clear()
        with self.assertRaisesRegex(ValueError, "human is there"):
            self.read()
        self.assertEqual(self.asked, [("tools",)])

    def test_a_check_that_only_stands_in_the_title(self):
        self.tab = Tab("<p>one moment</p>")
        self.tab.read = lambda: {"text": "one moment", "title": "Just a moment..."}
        with self.assertRaisesRegex(ValueError, "human is there"):
            self.read()
        self.assertEqual(len(self.asked), 1)

    def test_nothing_works(self):
        self.tab = ValueError("no")

        def broken():
            raise ValueError("The site returned HTTP 500")
        self.quick = broken
        with self.assertRaisesRegex(ValueError, "Tried: the user's browser: no; the quick reader: The site returned HTTP 500"):
            self.read()

    def test_switched_off(self):
        self.access.modes["web"] = "off"
        with self.assertRaises(NotRun):
            self.read()


def agent_web_page():
    return "quick text " * 60


if __name__ == "__main__":
    unittest.main()
