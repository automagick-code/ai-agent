"""Solvers for the short tests "Programs, by sight". They read the question and what stands on the picture (pages.json), and reckon in another way than the case does."""
import re

from core.short.screen_2 import WANT
from core.short.sight_1 import truth

SOLVE = {}


def solver(name):
    def keep(fn):
        SOLVE[name] = fn
        return fn
    return keep


def spot(t, key):
    x, y, w, h = t["at"][key]
    return {"x": int((x + w * .5) / 1.28), "y": int((y + h * .5) / .8)}


def t_(q):
    return truth(q.picture)


@solver("screen.chosen_file")
def _1(q):
    return {"name": t_(q)["chosen"]}


@solver("screen.newest_file")
def _2(q):
    return {"name": max((f["day"], f["name"]) for f in t_(q)["files"])[1]}


@solver("screen.biggest_file")
def _3(q):
    return {"name": max((f["kb"], f["name"]) for f in t_(q)["files"])[1]}


@solver("screen.count_kind")
def _4(q):
    end = re.search(r"end with (\.\w+)\?", q.text)[1]
    return {"count": len([1 for f in t_(q)["files"] if f["name"].endswith(end)])}


@solver("screen.what_it_asks")
def _5(q):
    return {"why": {"Save": "changes_not_saved", "Replace": "name_is_taken", "Continue": "no_rights", "Try again": "open_elsewhere"}[next(b for b in t_(q)["buttons"] if b in ("Save", "Replace", "Continue", "Try again"))]}


@solver("screen.ticked")
def _6(q):
    return {"names": [b["name"] for b in reversed(t_(q)["boxes"]) if b["on"]]}


@solver("screen.gray_ones")
def _7(q):
    return {"names": [b["name"] for b in reversed(t_(q)["boxes"]) if b["grey"]]}


@solver("screen.which_way")
def _8(q):
    return {"answer": t_(q)["way"].lower()}


@solver("screen.marked_cell")
def _9(q):
    return {"cell": t_(q)["here"]}


@solver("screen.read_cell")
def _10(q):
    t, (who, col) = t_(q), re.search(r"stands for (\w+) under (\w+)\?", q.text).groups()
    return {"number": t["cells"]["ABCDEFGH"[t["heads"].index(col)] + str(t["people"].index(who) + 2)]}


@solver("screen.press_file")
def _11(q):
    return spot(t_(q), "file " + re.search(r"the file (.+)\? Give", q.text)[1])


@solver("screen.press_tool")
def _12(q):
    return spot(t_(q), "tool " + next(v for k, v in {"empty folder": "New folder", "another name": "Rename", "get rid": "Delete", "send": "Share"}.items() if k in q.text))


def button(q):
    return next(right for said, right in WANT[t_(q)["kind"]] if said in q.text)


@solver("screen.which_button")
def _13(q):
    return {"button": button(q)}


@solver("screen.press_button")
def _14(q):
    return spot(t_(q), "button " + button(q))


@solver("screen.press_tab")
def _15(q):
    return spot(t_(q), "tab " + re.search(r"the tab (\w+)\?", q.text)[1])


@solver("screen.press_box")
def _16(q):
    return spot(t_(q), "box " + re.search(r'setting "(.+?)"', q.text)[1])


@solver("screen.press_cell")
def _17(q):
    return spot(t_(q), "cell " + re.search(r"the cell (\w\d+)\?", q.text)[1])
