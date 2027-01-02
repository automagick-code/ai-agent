"""Mouse and keyboard on a stand-in desktop: the numbers, the place, what is refused, and that the user wins."""
import unittest

from core import desktop, hands


class Fake:
    def __init__(self):
        self.log, self.pos, self.front, self.esc, self.moves = [], (5, 5), 1, False, 0
        self.rows = [{"id": 1, "title": "Notes", "rect": (100, 100, 500, 400), "small": False}, {"id": 2, "title": "Local Agent", "rect": (0, 0, 90, 90), "small": False}, {"id": 3, "title": "Shop - prices", "rect": (0, 0, 800, 600), "small": False}]
        self.parts = [{"type": "Text", "name": "Name", "rect": [50, 110, 100, 130]}, {"type": "Edit", "name": "Name", "value": "", "rect": [110, 110, 210, 130], "on": True}, {"type": "Pane", "name": "x", "rect": [0, 0, 9, 9]}, {"type": "Button", "name": "Save", "rect": [110, 150, 160, 170], "on": True},
                      {"type": "Text", "name": "Save", "rect": [115, 152, 150, 168]}, {"type": "Edit", "name": "Code", "secret": True, "rect": [110, 180, 210, 200], "on": True}, {"type": "Button", "name": "Send", "rect": [110, 210, 160, 230], "on": False}]

    windows = lambda s: s.rows                                                    # noqa: E731
    active = lambda s: s.front                                                    # noqa: E731
    title = lambda s, i: next((w["title"] for w in s.rows if w["id"] == i), "")   # noqa: E731
    rect = lambda s, i: next(w["rect"] for w in s.rows if w["id"] == i)           # noqa: E731
    whole = lambda s: (0, 0, 1920, 1080)                                          # noqa: E731
    under = lambda s, x, y: s.front                                               # noqa: E731
    controls = lambda s, i: s.parts                                               # noqa: E731
    cursor = lambda s: s.pos                                                      # noqa: E731
    escape = lambda s: s.esc                                                      # noqa: E731
    shot = lambda s, r: b"png"                                                    # noqa: E731

    def focus(self, i):
        self.front = i
        return True

    def move(self, x, y):
        self.moves += 1
        self.pos = (x, y)

    def button(self, name, down):
        self.log.append((name, down, self.pos))

    def key(self, code, down):
        self.log.append((code, down))

    def char(self, c):
        self.log.append(c)

    def wheel(self, n):
        self.log.append(("wheel", n))


class HandsTest(unittest.TestCase):
    def setUp(self):
        hands._view.clear()
        self.d = Fake()
        self.h = hands.Hands(self.d, "c", sleep=lambda s: None, eyes=lambda png, q: {"answer": "A red button.", "x": 500, "y": 100})

    def test_look_numbers_and_click(self):
        said = self.h.do({"op": "look", "window": "notes"})
        self.assertIn("2 Edit 'Name'", said)
        self.assertIn("3 Button 'Save'", said)
        self.assertNotIn("Pane", said)
        self.assertEqual(said.count("Save"), 1)
        self.h.do({"op": "click", "on": "3"})
        self.assertEqual(self.d.log, [("left", True, (135, 160)), ("left", False, (135, 160))])

    def test_the_fastest_way_presses_without_the_mouse(self):
        did = []
        self.d.act = lambda w, c, text=None: did.append((c["name"], text)) or c["name"] != "Name"
        h = hands.Hands(self.d, "c", sleep=lambda s: None, way="any")
        h.do({"op": "look", "window": "notes"})
        self.assertIn("without the mouse", h.do({"op": "click", "on": "Save"}))
        self.assertEqual((did, self.d.log), ([("Save", None)], []))
        h.do({"op": "type", "on": "name", "text": "a"})                         # this one can not be filled: mouse and keyboard
        self.assertEqual((did[1:], self.d.log[-1]), ([("Name", "a"), ("Name", None)], "a"))
        with self.assertRaises(ValueError):
            h.do({"op": "type", "on": "code", "text": "a"})
        self.d.esc = True
        with self.assertRaises(hands.Stopped):
            h.do({"op": "click", "on": "Save"})

    def test_his_words_choose_the_way(self):
        for text, way in (("rename the file on my computer", ""), ("open notepad using the mouse and keyboard", "hands"), ("do this on my computer using the mouse and keyboard in natural mode", "natural"), ("type it naturally in the window", "natural"), ("open notepad and type this, use natural", "natural"),
                          ("explain it naturally", ""), ("write a natural sounding mail and open it on my computer", ""), ("type a natural language query in the program", ""), ("type it in the window, not natural typing", "any"), ("do it without the mouse", "any"), ("my mouse is broken, which one shall i buy", "")):
            self.assertEqual(hands.heard("w", text), way, text)
        self.assertEqual(hands.Hands(self.d, "w", way="natural").way, "any")      # what he said last in this chat
        self.assertEqual(hands.Hands(self.d, "new", way="natural").way, "natural")  # else the setting
        hands._way.clear()

    def test_the_window_was_moved_since(self):
        self.h.do({"op": "look", "window": "notes"})
        self.d.rows[0]["rect"] = (200, 100, 600, 400)
        self.h.do({"op": "click", "on": "Save"})
        self.assertEqual(self.d.log[0][2], (235, 160))

    def test_type_and_keys(self):
        self.h.do({"op": "look", "window": "notes"})
        self.h.do({"op": "type", "on": "name", "text": "ä1\n"})
        self.assertEqual(self.d.log[2:], ["ä", "1", (13, True), (13, False)])
        self.d.log.clear()
        self.h.do({"op": "key", "keys": "ctrl+s enter"})
        self.assertEqual(self.d.log, [(17, True), (83, True), (83, False), (17, False), (13, True), (13, False)])

    def test_what_is_refused(self):
        self.h.do({"op": "look", "window": "notes"})
        for args, word in (({"op": "type", "on": "Code", "text": "x"}, "password"), ({"op": "look", "window": "local agent"}, "own window"), ({"op": "click", "on": "Send"}, "grey"), ({"op": "click", "on": "Nope"}, "op look"),
                           ({"op": "click", "x": 900, "y": 900}, "outside"), ({"op": "key", "keys": "win+l"}, "locks"), ({"op": "key", "keys": "hyper"}, "no key"), ({"op": "fly"}, "op is one of"), ({"op": "look", "window": "zzz"}, "Open now")):
            with self.assertRaises(ValueError) as e:
                self.h.do(args)
            self.assertIn(word, str(e.exception))
        self.assertEqual([x for x in self.d.log if x == "x"], [])
        self.assertNotIn("Local Agent", self.h.do({"op": "windows"}))

    def test_it_never_works_in_just_any_window(self):
        for args in ({"op": "type", "text": "x"}, {"op": "key", "keys": "enter"}, {"op": "click", "x": 200, "y": 200}, {"op": "scroll"}):
            with self.assertRaises(ValueError) as e:
                self.h.do(args)
            self.assertIn("which window", str(e.exception))
        self.assertEqual(self.d.log, [])

    def test_the_user_wins(self):
        self.h.do({"op": "look", "window": "notes"})
        self.d.esc = True
        self.assertRaises(hands.Stopped, self.h.do, {"op": "click", "on": "Save"})
        self.d.esc = False

    def his(self, *times):
        """His inputs: seconds since the last one, one value for each question of the app; then quiet for ever."""
        left, slept = list(times), []
        self.d.idle = lambda: left.pop(0) if left else 1e9
        return hands.Hands(self.d, "c", sleep=slept.append), slept

    def test_it_waits_until_he_is_quiet(self):
        h, slept = self.his(3, 4, 5, 1, 14.5)                     # he types, then stops
        said = h.do({"op": "click", "window": "notes", "x": 480, "y": 380})
        self.assertIn("It waited", said)
        self.assertGreater(sum(slept), 4)
        self.assertEqual(len(self.d.log), 2)

    def test_he_comes_in_between_and_the_click_is_done_once(self):
        h, _ = self.his(99, 99, 99, 0, 0, 14)                     # quiet, then he touches something while the mouse is on its way
        self.assertIn("Click", h.do({"op": "click", "window": "notes", "x": 480, "y": 380}))
        self.assertEqual(self.d.log, [("left", True, (480, 380)), ("left", False, (480, 380))])

    def test_he_moves_the_mouse(self):
        cursor, n = self.d.cursor, [0]

        def moved():
            n[0] += 1
            return (999, n[0]) if 6 < n[0] < 12 else cursor()
        self.d.cursor = moved
        slept = []
        said = hands.Hands(self.d, "c", sleep=slept.append).do({"op": "click", "window": "notes", "x": 480, "y": 380})
        self.assertIn("It waited", said)
        self.assertGreaterEqual(sum(slept), 15)
        self.assertEqual(len(self.d.log), 2)

    def test_half_a_text_is_not_typed_twice(self):
        h, _ = self.his(*[99] * 4, 0, 0, 14)
        said = h.do({"op": "type", "window": "notes", "text": "abcdefghijklmnopqrstuvwxyz"})
        self.assertIn("PAUSED in the middle", said)
        typed = [x for x in self.d.log if isinstance(x, str)]
        self.assertTrue(0 < len(typed) < 26)
        self.assertIn(f"{len(typed)} clicks or keys", said)

    def test_he_never_stops_and_esc(self):
        self.d.idle = lambda: 0
        with self.assertRaises(hands.Stopped) as e:
            hands.Hands(self.d, "c", sleep=lambda s: None).do({"op": "key", "window": "notes", "keys": "enter"})
        self.assertIn("half an hour", str(e.exception))
        self.d.esc = True
        with self.assertRaises(hands.Stopped):
            hands.Hands(self.d, "c", sleep=lambda s: None).do({"op": "key", "window": "notes", "keys": "enter"})
        self.assertEqual(self.d.log, [])

    def test_whose_input_it_was(self):
        d = desktop.Desktop.__new__(desktop.Desktop)
        clock = {"now": 5000, "last": 4000}
        d._now, d._last = lambda: clock["now"], lambda: clock["last"]
        self.assertEqual(d.idle(), 1.0)                             # his, a second ago
        d.own = 6000
        clock.update(now=6500, last=6010)                           # ours
        self.assertEqual(d.idle(), 2.5)                             # his last one is still that of 4000
        clock.update(now=9000, last=8900)
        self.assertEqual(d.idle(), 0.1)
        d.own, d.his = 0xFFFFFFF0, None                             # the clock of Windows begins again after 49 days
        clock.update(now=2000, last=1000)
        self.assertEqual(d.idle(), 1.0)

    def test_typing_stops_when_another_window_comes(self):
        self.h.do({"op": "look", "window": "notes"})
        self.d.char = lambda c: (self.d.log.append(c), setattr(self.d, "front", 3))
        with self.assertRaises(hands.Stopped) as e:
            self.h.do({"op": "type", "text": "a long text"})
        self.assertIn("Shop", str(e.exception))
        self.assertLess(len(self.d.log), 7)

    def test_see_gives_a_place(self):
        self.assertEqual(self.h.do({"op": "see", "window": "notes", "question": "where is the red button?"}), "A red button. (at x 300, y 130)")

    def test_a_picture_file(self):
        self.assertTrue(desktop.png(2, 1, b"\x01\x02\x03\x00" * 2).startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
