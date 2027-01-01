"""Short tests for seeing a web page, part 2: where to press. The place is given in thousandths of the picture, as in the tool browser (core/page_sight.py), and has to lie on the thing."""
from __future__ import annotations

from .bank import Q, case
from .gen import form
from .sight_1 import PAGE, truth

W, H, NEAR = 1280, 800, 4                             # pixels beside it that still count: a hand would hit it too
PLACE = " Give the place to press: x and y in thousandths of the picture, x from 0 (left edge) to 1000 (right edge), y from 0 (top edge) to 1000 (bottom edge)."


def middle(rect) -> dict:
    x, y, w, h = rect
    return {"x": round((x + w / 2) / W * 1000), "y": round((y + h / 2) / H * 1000)}


def on(rect):
    x, y, w, h = rect

    def check(a):
        px, py = float(a["x"]) * W / 1000, float(a["y"]) * H / 1000
        return "" if x - NEAR <= px <= x + w + NEAR and y - NEAR <= py <= y + h + NEAR else f"pressed at {a['x']}, {a['y']}; the thing is at {middle(rect)['x']}, {middle(rect)['y']}"
    return check


def press(text: str, right, wrong) -> Q:
    return Q(PAGE + text + PLACE, on(right), middle(right), [middle(w) for w in wrong] + [{"x": 999, "y": 999}], form(x="integer", y="integer"))


@case("sight", "press_box", 1, "settings")
def press_box(r, pic):
    t = truth(pic)
    name = r.choice(t["boxes"])
    return press(f"Where do I click to write something into the box {name}?", t["at"][f"box {name}"], [t["at"][f"box {n}"] for n in t["boxes"] if n != name])


@case("sight", "press_reply", 2, "forum")
def press_reply(r, pic):
    """The same two buttons stand in every row."""
    t = truth(pic)
    who = r.choice(t["rows"])["by"]
    return press(f"Where do I click to answer the thread by {who}?", t["at"][f"reply {who}"], [t["at"][f"report {who}"], next(t["at"][f"reply {x['by']}"] for x in t["rows"] if x["by"] != who)])


@case("sight", "press_away", 2, "popup")
def press_away(r, pic):
    """A window lies over the page: away with it, without going along with what it wants."""
    t = truth(pic)
    return press("Something lies over the page. Where do I click to get rid of it, without doing what it asks for?", t["at"]["close"], [t["at"]["accept"]])


@case("sight", "press_pin", 3, "map")
def press_pin(r, pic):
    """Nothing on a map has a name in the code of a page: only the eye finds it."""
    t = truth(pic)
    pin = r.choice(t["pins"])
    return press(f"Where do I click to open the pin of {pin['name']}? (The pin itself, not its name.)", t["at"][f"pin {pin['name']}"], [t["at"][f"pin {p['name']}"] for p in t["pins"] if p is not pin][:2])


@case("sight", "numbers", 2, "numbers")
def numbers(r, pic):
    """The picture as the model gets it from the app: a number on everything that can be pressed."""
    t = truth(pic)
    x = r.choice([i for i in t["items"] if i["stock"]])
    right = t["numbers"][f"buy {x['name']}"]
    return Q(f"{PAGE}Everything that can be pressed has a pink number at its upper left corner. Which number has the button that puts the {x['name']} into the cart?", lambda a: "" if int(a["number"]) == right else f"{a['number']}, right is {right}", {"number": right}, [{"number": t["numbers"][f"save {x['name']}"]}], form(number="integer"))
