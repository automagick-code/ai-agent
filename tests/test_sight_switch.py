"""Another model for looking at websites (core/sight_switch.py): loaded once in a reply, when it looks, and back at the end."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import sight_switch, switcher, timers

HOME, EYES, BLIND = "a::Q4", "v::IQ3", "b::Q4"


class Switch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base, self.loaded, self.now = Path(tmp.name), [], HOME
        have = {HOME: "mm", EYES: "mm", BLIND: None}
        self.app = NS(base=self.base, server=NS(status=lambda: {"state": "ready", "key": self.now, "label": self.now}), find_quant=lambda k: ({"name": k[0]}, {"quant": "Q", "key": k, "mmproj": have[k]}),
                      get_scan=lambda: {"models": [{"name": k[0], "quants": [{"key": k, "quant": "Q", "mmproj": m}]} for k, m in have.items()]})
        for p in (mock.patch.object(switcher, "_held", lambda app, chat: self.held), mock.patch.object(sight_switch.usage, "context_size", lambda p: 50000), mock.patch.object(sight_switch.approvals, "wait", self.wait)):
            p.start()
            self.addCleanup(p.stop)
        self.held, self.yes, self.asked = "", True, 0
        switcher.choose(self.base, "sight", EYES)

    def wait(self, info):
        self.asked += 1
        yield {"type": "approve", **info}
        return self.yes

    def load(self, key):
        self.loaded.append(key)
        self.now = key

    def go(self, way="auto", chat="c1", looks=True, timed=False, trial=False, inside=None):
        access = NS(opt={"browser.model": way, "browser.model_timed": timed}.get, trial=trial)
        fit = NS(s=NS(window=1))
        one = sight_switch.Sight(self.app, 1, access, chat, fit, self.load, inside, lambda s: None)
        list(one())                                   # before it looked: nothing
        self.assertEqual(self.loaded, [])
        self.soon = one.soon()
        access.looked = looks
        for _ in range(4):
            list(one())
        self.window = fit.s.window
        one.back()
        got, self.loaded, self.now = self.loaded, [], HOME
        return got

    def test_once_there_and_back(self):
        self.assertEqual(self.go(), [EYES, HOME])
        self.assertEqual((self.soon, self.window), (True, 50000))
        self.assertEqual(self.go(looks=False), [])    # only read, never looked
        self.assertEqual(self.go(way="off"), [])
        self.assertFalse(self.soon)
        self.assertEqual(self.go(trial=True), [])

    def test_asking(self):
        self.assertEqual((self.go(way="ask"), self.asked), ([EYES, HOME], 1))
        self.yes = False
        self.assertEqual((self.go(way="ask"), self.asked), ([], 2))      # not asked again at each look

    def test_timed_jobs(self):
        chat = timers.MARK + "3"
        self.assertEqual(self.go(chat=chat), [])
        self.assertEqual(self.go(chat=chat, timed=True), [EYES, HOME])
        self.assertEqual((self.go(way="ask", chat=chat, timed=True), self.asked), ([], 0))      # nobody is there

    def test_when_not(self):
        self.held = "another chat works"
        self.assertEqual(self.go(), [])
        self.held = ""
        for key in (BLIND, HOME, "stay"):
            switcher.choose(self.base, "sight", key)
            self.assertEqual(self.go(), [], key)

    def test_the_other_switch_waits_meanwhile(self):
        ran = []

        class Inside:
            def __call__(self):
                ran.append("in")
                yield from ()

            def back(self):
                ran.append("back")
        self.go(inside=Inside())
        self.assertEqual(ran, ["in", "in"])           # the turn before, and the one in which it looked; not after that, and not at the end
        ran.clear()
        self.go(looks=False, inside=Inside())
        self.assertEqual(ran, ["in"] * 5 + ["back"])

    def test_who_can_see(self):
        self.assertEqual([m["key"] for m in sight_switch.eyes(self.app)], [HOME, EYES])


if __name__ == "__main__":
    unittest.main()
