"""How the mouse goes to a button, and where in it it clicks (his wish 12-27 10:49 and 23:14): it finds the button, knows its size, goes there for real and clicks at another spot inside each time. How it goes there follows from the way he chose (core/manner.py): Natural in a bend, else straight and quick.
It is there so that he can follow it with his eyes and so that programs that watch the pointer (games, drawing) see a movement. Not for getting past checks that ask whether a person sits there: those stay his."""
from __future__ import annotations

import math
import random

PACE = {"slow": 620, "normal": 1500, "quick": 3600}   # pixels a second in the middle of the way
STEP = {"even": .008, "natural": .011}
SAME = {"Slider", "ScrollBar", "Thumb", "Spinner", "SplitButton", "TitleBar", "TabItem", "TreeItem", "Image", "Custom", "Pane", "Table", "DataItem", "Header", "HeaderItem"}      # another spot in these means something else: the middle
TEXT = {"Edit", "Document"}


def spot(c: dict, how: str = "random", rnd=random) -> tuple[int, int]:
    """A place inside of the control c {"type", "rect", "value"}, never on its edge."""
    x, y = _spot(c, how, rnd)
    left, top, right, bottom = c["rect"]
    return max(min(x, right - 2), left + 1), max(min(y, bottom - 2), top + 1)


def _spot(c: dict, how: str, rnd) -> tuple[int, int]:
    left, top, right, bottom = c["rect"]
    x, y, wide, high = (left + right) / 2, (top + bottom) / 2, right - left, bottom - top
    if how != "random" or wide < 6 or high < 6 or c.get("type") in SAME:
        return left + int(wide) // 2, top + int(high) // 2

    def around(middle: float, size: float, share: float) -> float:
        return middle + max(-1.0, min(1.0, rnd.gauss(0, .45))) * size / 2 * share      # mostly near the middle, never at the edge
    if c.get("type") in TEXT and str(c.get("value") or "").strip():      # something stands in it: behind the text, not in the middle of a word
        if high > 60:
            return round(right - wide * rnd.uniform(.06, .2)), round(bottom - high * rnd.uniform(.08, .2))
        return round(right - wide * rnd.uniform(.05, .18)), round(around(y, high, .4))
    if c.get("type") == "Hyperlink":                  # over two lines the box is larger than the words
        return round(around(x, wide, .3)), round(around(y, min(high, 24), .3))
    if c.get("type") == "ComboBox":                   # the arrow, at the right
        return round(right - min(wide * .5, 14) + rnd.uniform(-3, 3)), round(around(y, high, .4))
    if c.get("type") in ("CheckBox", "RadioButton"):      # the sign stands at the left, the words behind it
        return round(left + min(wide / 2, high / 2) + rnd.uniform(-2, 2)), round(around(y, high, .3))
    return round(around(x, wide, .62)), round(around(y, high, .56))


def path(a: tuple[int, int], b: tuple[int, int], how: str = "natural", pace: str = "normal", rnd=random) -> list[tuple[int, int, float]]:
    """[(x, y, seconds to wait after it)] from a to b; the last one is b itself. how: jump, even (straight), natural (a slight bend, slower at both ends, a little trembling on a long way)."""
    (ax, ay), (bx, by) = a, b
    far = math.hypot(bx - ax, by - ay)
    if how == "jump" or far < 2:
        return [(bx, by, .02)]
    each = STEP.get(how, .011)
    if how == "even":
        n = max(1, min(200, round(far / PACE.get(pace, 1500) / each)))
        return [(round(ax + (bx - ax) * k / n), round(ay + (by - ay) * k / n), each) for k in range(1, n + 1)]
    seconds = (.12 + far / PACE.get(pace, 1500) * 1.4) * rnd.uniform(.88, 1.15)
    n = max(4, min(260, round(seconds / each)))
    bend = min(far * .11, 70) * rnd.uniform(-1, 1)
    nx, ny = -(by - ay) / far, (bx - ax) / far        # square to the way
    top = rnd.uniform(.35, .6)                        # where the bend is widest
    out = []
    for k in range(1, n + 1):
        t = k / n
        s = t * t * t * (t * (6 * t - 15) + 10)       # slow, quick, slow
        arc = math.sin(math.pi * (s ** (math.log(.5) / math.log(top)))) * bend
        shake = rnd.uniform(-.7, .7) if far > 150 and .1 < t < .9 else 0
        out.append((round(ax + (bx - ax) * s + nx * (arc + shake)), round(ay + (by - ay) * s + ny * (arc + shake)), each * rnd.uniform(.85, 1.2)))
    out[-1] = (bx, by, rnd.uniform(.04, .12))         # it rests for a moment before it presses
    return out
