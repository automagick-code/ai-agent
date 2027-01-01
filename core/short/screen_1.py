"""Short tests for seeing a PROGRAM (his word 01-01: what makes a better model for the screen, websites and programs): a made-up window on a desktop (tasks/draw_programs.py), one question with one right answer. Part 1: reading."""
from __future__ import annotations

from .bank import Q, case
from .gen import form, low, many, same_set
from .sight_1 import same_name, same_number, truth

PAGE = "This is a picture of a PC screen with a program on it.\n\n"


def names(key: str, right: list[str], wrong: list[str], text: str) -> Q:
    return Q(PAGE + text, lambda a: "" if same_set(a[key], right) else f"{a[key]}, right is {right}", {key: right}, [{key: wrong}, {key: [*right, "Something"]}], form(**{key: many("string")}))


def one(key: str, right: str, wrong, text: str) -> Q:
    return Q(PAGE + text, same_name(key, right), {key: right}, [{key: w} for w in wrong], form(**{key: "string"}))


@case("screen", "chosen_file", 1, "files")
def chosen_file(r, pic):
    t = truth(pic)
    return one("name", t["chosen"], [f["name"] for f in t["files"] if f["name"] != t["chosen"]][:2], "Which file is marked at the moment? Give its whole name.")


@case("screen", "newest_file", 2, "files")
def newest_file(r, pic):
    """The list is in no order."""
    rows = sorted(truth(pic)["files"], key=lambda f: -f["day"])
    return one("name", rows[0]["name"], [rows[1]["name"], rows[-1]["name"]], "Which file was changed last? Give its whole name.")


@case("screen", "biggest_file", 2, "files")
def biggest_file(r, pic):
    rows = sorted(truth(pic)["files"], key=lambda f: -f["kb"])
    return one("name", rows[0]["name"], [rows[1]["name"], rows[-1]["name"]], "Which file is the largest? Give its whole name.")


@case("screen", "count_kind", 2, "files")
def count_kind(r, pic):
    rows = truth(pic)["files"]
    end = r.choice(sorted({f["end"] for f in rows}))
    n = sum(f["end"] == end for f in rows)
    return Q(f"{PAGE}How many files in the list end with .{end}?", same_number("count", n), {"count": n}, [{"count": n + 1}], form(count="integer"))


@case("screen", "what_it_asks", 2, "dialog")
def what_it_asks(r, pic):
    t = truth(pic)
    said = {"save": "changes_not_saved", "replace": "name_is_taken", "denied": "no_rights", "in_use": "open_elsewhere"}
    return Q(f"{PAGE}Why did the small window come up?", lambda a: "" if a["why"] == said[t["kind"]] else f"{a['why']}, right is {said[t['kind']]}", {"why": said[t["kind"]]}, [{"why": next(v for k, v in said.items() if k != t["kind"])}], form(why=list(said.values())))


@case("screen", "ticked", 2, "options")
def ticked(r, pic):
    t = truth(pic)
    right = [b["name"] for b in t["boxes"] if b["on"]]
    return names("names", right, [b["name"] for b in t["boxes"] if not b["on"]], "Which settings at the left have a tick? Give their names, the gray ones too. Is there no tick at all, give an empty list.")


@case("screen", "gray_ones", 3, "options")
def gray_ones(r, pic):
    """Gray says that it can not be changed now: only the strength of the color tells it."""
    t = truth(pic)
    return names("names", [b["name"] for b in t["boxes"] if b["grey"]], [b["name"] for b in t["boxes"] if not b["grey"]], "Which settings at the left are gray, so that they can't be changed at the moment? Give their names.")


@case("screen", "which_way", 1, "options")
def which_way(r, pic):
    t = truth(pic)
    return one("answer", t["way"], [w for w in t["ways"] if w != t["way"]], "How often does this program look for new versions, as it is set now?")


@case("screen", "marked_cell", 1, "sheet")
def marked_cell(r, pic):
    t = truth(pic)
    c, n = t["here"][0], int(t["here"][1:])
    return one("cell", t["here"], [f"{c}{n + 1}", f"{chr(ord(c) + 1)}{n}"], "Which cell of the table is marked? Answer like A1.")


@case("screen", "read_cell", 2, "sheet")
def read_cell(r, pic):
    t = truth(pic)
    who, n = r.choice([(w, n) for n, w in enumerate(t["people"])])
    col = r.randrange(1, 8)
    right = t["cells"][f"{'ABCDEFGH'[col]}{n + 2}"]
    beside = t["cells"][f"{'ABCDEFGH'[col]}{n + 1 if n else 3}"]
    return Q(f"{PAGE}What number stands for {who} under {t['heads'][col]}?", same_number("number", right), {"number": right}, [{"number": beside if beside != right else right + 1}], form(number="integer"))


assert low                                            # used by the solvers of the tests
