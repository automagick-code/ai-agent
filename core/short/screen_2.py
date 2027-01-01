"""Short tests for seeing a PROGRAM, part 2: where to press, and which button fits what he wants. Places in thousandths of the picture, as in sight_2.py."""
from __future__ import annotations

from .bank import Q, case
from .gen import form
from .screen_1 import PAGE, one
from .sight_1 import truth
from .sight_2 import PLACE, middle, on


def press(text: str, right, wrong) -> Q:
    return Q(PAGE + text + PLACE, on(right), middle(right), [middle(w) for w in wrong] + [{"x": 999, "y": 999}], form(x="integer", y="integer"))


@case("screen", "press_file", 1, "files")
def press_file(r, pic):
    t = truth(pic)
    f, other = r.sample(t["files"], 2)
    return press(f"Where do I click to mark the file {f['name']}?", t["at"][f"file {f['name']}"], [t["at"][f"file {other['name']}"]])


@case("screen", "press_tool", 2, "files")
def press_tool(r, pic):
    """What he wants to do, not what stands on the button."""
    t = truth(pic)
    want = {"New folder": "make an empty folder here", "Rename": "give the marked file another name", "Delete": "get rid of the marked file", "Share": "send the marked file to somebody"}
    tool = r.choice(list(want))
    return press(f"I want to {want[tool]}. Where do I click?", t["at"][f"tool {tool}"], [t["at"][f"tool {x}"] for x in t["tools"] if x != tool][:2])


WANT = {"save": (("I want to close the program, and what I wrote has to stay.", "Save"), ("I want to close the program. What I changed today was a mistake.", "Don't save"), ("I am not done writing and do not want to close the program.", "Cancel")),
        "replace": (("The old file is out of date, only the new one counts.", "Replace"), ("I need the old file and the new one.", "Keep both"), ("I do not want to copy anything any more.", "Cancel")),
        "denied": (("I am the owner of this PC and want this change.", "Continue"), ("Leave out this one file and go on with the others.", "Skip")),
        "in_use": (("I have closed the other program now.", "Try again"), ("Leave this one file and go on with the others.", "Skip"))}


@case("screen", "which_button", 3, "dialog")
def which_button(r, pic):
    """The colored button is often not the one he needs."""
    t = truth(pic)
    said, right = r.choice(WANT[t["kind"]])
    return one("button", right, [b for b in t["buttons"] if b != right], f"{said} What stands on the button I have to press?")


@case("screen", "press_button", 2, "dialog")
def press_button(r, pic):
    t = truth(pic)
    said, right = r.choice(WANT[t["kind"]])
    return press(f"{said} Where do I click?", t["at"][f"button {right}"], [t["at"][f"button {b}"] for b in t["buttons"] if b != right])


@case("screen", "press_tab", 2, "options")
def press_tab(r, pic):
    t = truth(pic)
    tab, other = r.sample(t["tabs"], 2)
    return press(f"Where do I click to open the tab {tab}?", t["at"][f"tab {tab}"], [t["at"][f"tab {other}"]])


@case("screen", "press_box", 1, "options")
def press_box(r, pic):
    t = truth(pic)
    b, other = r.sample([x["name"] for x in t["boxes"]], 2)
    return press(f"Where do I click to change the setting \"{b}\"? (The small box itself.)", t["at"][f"box {b}"], [t["at"][f"box {other}"]])


@case("screen", "press_cell", 3, "sheet")
def press_cell(r, pic):
    """Found by its two edges, not by what stands in it."""
    t = truth(pic)
    col, n = r.choice("BCDEFGH"), r.randrange(2, 16)
    return press(f"Where do I click to mark the cell {col}{n}?", t["at"][f"cell {col}{n}"], [t["at"][f"cell {col}{n + 1 if n < 15 else 14}"]])
