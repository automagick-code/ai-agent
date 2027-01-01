"""His click on a link brings the browser to the front (core/link_front.py), and what fills the memory (core/ram_use.py)."""
import unittest
from unittest import mock

from core import link_front, ram_use


class Desk:
    """A pretend Windows: Symphony (Edge) in front, two windows of Brave behind it."""
    def __init__(self):
        self.front, self.asked = 1, []
        self.w = {1: ("Symphony", "msedge.exe"), 2: ("Agent page", "brave.exe"), 3: ("News", "brave.exe"), 4: ("Letter", "word.exe")}

    def windows(self): return [{"id": i, "title": t} for i, (t, _p) in self.w.items()]
    def program(self, i): return "C:\\Programs\\" + self.w[i][1]
    def active(self): return self.front
    def focus(self, i): self.asked.append(i); self.front = i; return True


class Front(unittest.TestCase):
    def go(self, change, program="brave.exe"):
        d, n = Desk(), [0]
        before = link_front.its(d, program)

        def sleep(_s):
            n[0] += 1
            if n[0] == 3:
                change(d)
        return link_front.after(d, program, before, 1, sleep=sleep), d

    def test_its_page_in_front_when_he_wants_it(self):
        from core import bridge, his_tab
        for place, want in (("front", 1), ("tab", 0), ("window", 0)):
            tab, asked = his_tab.Tab(lambda: []), []
            tab.place = place
            with mock.patch.object(link_front, "soon", asked.append), mock.patch.object(bridge, "call", lambda *a, **k: {"tab": 5, "url": "https://a.test/"}), mock.patch.object(bridge, "status", lambda: {"browser": "Brave"}):
                tab.go("https://a.test/")
                tab.go("https://a.test/2")                # only its first page takes the front
            self.assertEqual(asked, ["Brave"] * want)
        self.assertEqual([link_front.named(x) for x in ("Brave", "Google Chrome", "Microsoft Edge", "")], ["brave.exe", "chrome.exe", "msedge.exe", ""])

    def test_the_window_with_the_new_page_comes(self):
        ok, d = self.go(lambda d: d.w.update({3: ("Ebay", "brave.exe")}))
        self.assertEqual((ok, d.asked), (True, [3]))      # not the window of the agent, which stands before it

    def test_a_new_window(self):
        self.assertEqual(self.go(lambda d: d.w.update({9: ("Ebay", "brave.exe")}))[1].asked, [9])

    def test_nothing_to_see_then_the_front_one(self):
        self.assertEqual(self.go(lambda d: None)[1].asked, [2])

    def test_he_went_elsewhere(self):
        ok, d = self.go(lambda d: setattr(d, "front", 4))
        self.assertEqual((ok, d.asked), (False, []))

    def test_a_window_for_a_blink_does_not_end_it(self):
        """12-30 21:16: something came up for a moment while the page was opened, and the browser stayed behind."""
        d, n = Desk(), [0]
        before = link_front.its(d, "brave.exe")

        def sleep(_s):
            n[0] += 1
            d.front = {1: 777, 2: 4, 3: 0}.get(n[0], 1)      # one that nobody sees, one that is gone at once, none
            if n[0] == 6:
                d.w[3] = ("Ebay", "brave.exe")
        said = []
        self.assertTrue(link_front.after(d, "brave.exe", before, 1, sleep=sleep, say=said.append))
        self.assertEqual((d.asked, said), ([3], ["brought to the front"]))

    def test_windows_says_no(self):
        d, said = Desk(), []
        d.focus = lambda i: d.asked.append(i) and False
        self.assertFalse(link_front.after(d, "brave.exe", link_front.its(d, "brave.exe"), 1, sleep=lambda s: None, say=said.append))
        self.assertEqual(len(d.asked), 4)             # not on and on
        self.assertEqual(said, ["it stayed behind: 2 windows of brave.exe"])

    def test_edge_is_his_browser(self):
        d = Desk()
        self.assertEqual(link_front.its(d, "msedge.exe"), [])      # never Symphony's own window

    def test_the_command_in_windows(self):
        self.assertEqual(link_front.exe('"C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe" --single-argument %1'), "brave.exe")
        self.assertEqual(link_front.exe(""), "")

    def test_memory_of_the_model(self):
        gb = 2**30
        got = ram_use.look([{"name": "llama-server.exe", "working": 22 * gb, "own": 3 * gb, "asked": 5 * gb}, {"name": "brave.exe", "working": 2 * gb, "own": gb, "asked": gb}])
        self.assertEqual((got["model"], got["others"]), ([{"working": 22.0, "own": 3.0, "file": 19.0, "asked": 5.0, "since": ""}], 1.0))


if __name__ == "__main__":
    unittest.main()
