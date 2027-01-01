"""The tabs of the model go, also when its answer ended with a question (his word 12-30 21:16)."""
import threading
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from core import bridge, browse, options, quiet, tab_keeper


class Tab:
    def __init__(self, his=False):
        self.his, self.id, self.closed = his, 7, 0

    def close(self):
        self.closed += 1


class Keeper(unittest.TestCase):
    def setUp(self):
        self.set = {}
        usual = options.Options({})
        self.access = NS(base="b", chat_id="c", opt=lambda k: self.set.get(k, usual(k)))
        self.tab = browse._tabs[browse._key(self.access)] = Tab()
        self.addCleanup(browse._tabs.clear)
        self.addCleanup(tab_keeper._waits.clear)
        there = mock.patch.object(bridge, "there", lambda: True)
        there.start()
        self.addCleanup(there.stop)

    def test_it_waits_then_goes(self):
        tab_keeper.wait(self.access, lambda: 0)
        self.assertEqual((tab_keeper.look(lambda: 1799), self.tab.closed), (0, 0))
        self.assertEqual((tab_keeper.look(lambda: 1800), self.tab.closed), (1, 1))
        self.assertEqual(browse._tabs, {})
        self.assertEqual(tab_keeper.look(lambda: 2999), 0)

    def test_he_answers_in_time(self):
        tab_keeper.wait(self.access, lambda: 0)
        tab_keeper.busy(self.access)
        self.assertEqual((tab_keeper.look(lambda: 9999), self.tab.closed), (0, 0))

    def test_his_own_tab_stays(self):
        self.tab.his = True
        tab_keeper.wait(self.access, lambda: 0)
        tab_keeper.look(lambda: 9999)
        self.assertEqual(self.tab.closed, 0)

    def test_another_tab_meanwhile(self):
        tab_keeper.wait(self.access, lambda: 0)
        new = browse._tabs[browse._key(self.access)] = Tab()
        tab_keeper.look(lambda: 9999)
        self.assertEqual((self.tab.closed, new.closed), (0, 0))

    def sweeps(self, how):
        stop, asked, n = threading.Event(), [], [0]
        stop.wait = lambda s: n.__setitem__(0, n[0] + 1) or n[0] > 3
        with mock.patch.object(browse, "tidy", lambda a=None, most=None: asked.append(1)), mock.patch.object(tab_keeper.time, "monotonic", lambda: 1000.0):
            tab_keeper.run(NS(settings=NS(load=lambda: {"agent": {"browser.tabs": how}})), stop)
        return len(asked)

    def test_the_sweep(self):
        self.assertEqual((self.sweeps("close"), self.sweeps("keep")), (1, 0))


class Few(Keeper):
    """12-31 21:11: never more than a few tabs, and none for ever while a job hangs."""
    def many(self, n):
        browse._tabs.clear()
        out = []
        for k in range(n):
            t = browse._tabs[("b", f"c{k}")] = Tab()
            t.id, t.used = k + 1, float(k)
            out.append(t)
        return out

    def test_room_for_one_more(self):
        asked, tabs = [], self.many(5)
        with mock.patch.object(bridge, "call", lambda op, *a, **k: asked.append((op, k))), mock.patch.object(quiet, "untouched", lambda: 5):
            browse.room(self.access)
        self.assertEqual([t.closed for t in tabs], [1, 1, 0, 0, 0])
        self.assertEqual(asked, [("tidy", {"keep": [3, 4, 5], "most": 3})])
        self.set["browser.tabs"] = "keep"
        self.set["browser.tabs_most"] = 1
        browse.room(self.access)
        self.assertEqual(tabs[4].closed, 0)

    def test_in_front_counts_only_while_he_is_there(self):
        """01-01 06:55: three were still there in the morning."""
        asked = []
        for still in (5, 3500, 3700):
            with mock.patch.object(bridge, "call", lambda op, *a, **k: asked.append(k.get("away", False))), mock.patch.object(quiet, "untouched", lambda still=still: still):
                browse.tidy()
        self.assertEqual(asked, [False, False, True])

    def test_a_tab_nobody_uses(self):
        tabs = self.many(3)
        tabs[0].his = True
        self.assertEqual(tab_keeper.idle(30, lambda: 1801.5), 1)
        self.assertEqual([t.closed for t in tabs], [0, 1, 0])
        self.assertEqual(tab_keeper.idle(0, lambda: 9e9), 0)


if __name__ == "__main__":
    unittest.main()
