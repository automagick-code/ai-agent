"""The tabs of the model go, also when its answer ended with a question (his word 12-30 21:16)."""
import threading
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from core import bridge, browse, options, tab_keeper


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
        self.assertEqual((tab_keeper.look(lambda: 299), self.tab.closed), (0, 0))
        self.assertEqual((tab_keeper.look(lambda: 300), self.tab.closed), (1, 1))
        self.assertEqual(browse._tabs, {})
        self.assertEqual(tab_keeper.look(lambda: 999), 0)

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
        with mock.patch.object(browse, "tidy", lambda a=None: asked.append(1)), mock.patch.object(tab_keeper.time, "monotonic", lambda: 1000.0):
            tab_keeper.run(NS(settings=NS(load=lambda: {"agent": {"browser.tabs": how}})), stop)
        return len(asked)

    def test_the_sweep(self):
        self.assertEqual((self.sweeps("close"), self.sweeps("keep")), (1, 0))


if __name__ == "__main__":
    unittest.main()
