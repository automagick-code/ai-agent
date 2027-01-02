"""core/pointer.py: always inside the button, never in the middle of a word, the way ends where it should."""
import random
import unittest

from core import pointer


class Pointer(unittest.TestCase):
    def test_the_spot_is_inside_and_changes(self):
        rnd, seen = random.Random(1), set()
        for type_, value in (("Button", ""), ("Edit", ""), ("Edit", "text"), ("Document", "text"), ("Hyperlink", ""), ("ComboBox", ""), ("CheckBox", ""), ("ListItem", "")):
            for rect in ([100, 100, 220, 130], [0, 0, 8, 8], [10, 10, 700, 500], [-900, -300, -800, -280]):
                for _ in range(300):
                    x, y = pointer.spot({"type": type_, "rect": rect, "value": value}, "random", rnd)
                    self.assertTrue(rect[0] < x < rect[2] and rect[1] < y < rect[3], (type_, rect, x, y))
                    seen.add((x, y))
        self.assertGreater(len(seen), 500)

    def test_the_middle_and_behind_the_text(self):
        c = {"type": "Button", "rect": [100, 100, 200, 140]}
        self.assertEqual(pointer.spot(c, "middle"), (150, 120))
        self.assertEqual(pointer.spot({**c, "type": "Slider"}), (150, 120))
        self.assertTrue(all(pointer.spot({**c, "type": "Edit", "value": "some words"})[0] > 175 for _ in range(100)))

    def test_the_way(self):
        rnd = random.Random(3)
        for how in ("jump", "even", "natural"):
            for a, b in (((0, 0), (1900, 900)), ((5, 5), (6, 5)), ((800, 20), (30, 700))):
                rows = pointer.path(a, b, how, "normal", rnd)
                self.assertEqual(rows[-1][:2], b)
                self.assertLess(sum(r[2] for r in rows), 3.5)
        long_ = pointer.path((0, 0), (1900, 0), "natural", "normal", rnd)
        gaps = [q[0] - p[0] for p, q in zip(long_, long_[1:])]
        self.assertGreater(max(gaps), 4 * max(1, gaps[2]))      # slow, quick, slow
        self.assertLess(max(abs(r[1]) for r in long_), 80)
        self.assertGreater(sum(r[2] for r in pointer.path((0, 0), (1900, 0), "natural", "slow", rnd)), sum(r[2] for r in pointer.path((0, 0), (1900, 0), "natural", "quick", rnd)) * 2)


if __name__ == "__main__":
    unittest.main()
