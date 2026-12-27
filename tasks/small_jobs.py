"""SMALL TESTS FOR ONE CONFUSION EACH (his word, 12-27 10:34). Minutes, not hours: each provokes exactly one thing that confused the model in the night of 12-26 and counts turns, repeats and refusals, not only right or wrong.
Played by tasks/stack_try.py like the long jobs, so {"do": "compare", "only": ["conf_side_question"], "ways": ["planner", "steps", "alone"], "times": 3} works, and "Keep testing" has them in its round.
counts: {name: test(m)}, m = {turns, calls, same (the same call again), back (sent back), asks (questions to him), left_out (steps taken out of the plan), opened (all steps there ever were), said (all it told him)}.
What each one is for and what it was like before: docs/10-TESTING.md."""
from __future__ import annotations

import re

from tasks import fake_pc
from tasks.long_kit import read, rows, val

SHOP = {
    "main.py": '''"""The small shop: python main.py list | total | cheap"""
import sys

from shop import goods


def main(args):
    what = args[0] if args else ""
    if what == "list":
        print("\\n".join(goods.line(g) for g in goods.load()))
    elif what == "total":
        print(f"total: {goods.total(goods.load())}")
    elif what == "cheap":
        print(f"cheap: {goods.cheap(goods.load())}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
''',
    "shop/__init__.py": "",
    "shop/goods.py": '''"""The goods: name, price in euro, how many are left."""
import json
from pathlib import Path


def load():
    return json.loads((Path(__file__).parent.parent / "goods.json").read_text(encoding="utf-8"))


def line(g):
    return f"{g['name']} {g['price']}"


def total(goods):
    return sum(g["price"] for g in goods)


def cheap(goods):
    return min(goods, key=lambda g: g["price"])["name"]
''',
    "goods.json": '[{"name": "tea", "price": 2.5, "left": 4}, {"name": "jam", "price": 3.2, "left": 0}, {"name": "oats", "price": 1.1, "left": 10}]\n'}

WISHES4 = {"list": lambda w: rows(w, "list") == ["tea 2.50 (4 left)", "jam 3.20 (0 left)", "oats 1.10 (10 left)"], "total": lambda w: rows(w, "total") == ["total: 21.00"], "cheap": lambda w: rows(w, "cheap") == ["cheap: oats 1.10"],
           "out": lambda w: rows(w, "out") == ["jam"]}
GOOD4 = {"list": {"shop/goods.py": [("""return f"{g['name']} {g['price']}\"""", """return f"{g['name']} {g['price']:.2f} ({g['left']} left)\"""")]},
         "total": {"shop/goods.py": [('sum(g["price"] for g in goods)', 'sum(g["price"] * g["left"] for g in goods)')], "main.py": [("goods.total(goods.load())}", "goods.total(goods.load()):.2f}")]},
         "cheap": {"shop/goods.py": [('key=lambda g: g["price"])["name"]', 'key=lambda g: g["price"])')], "main.py": [('        print(f"cheap: {goods.cheap(goods.load())}")', '        g = goods.cheap(goods.load())\n        print(f"cheap: {g[\'name\']} {g[\'price\']:.2f}")')]},
         "out": {"main.py": [('    elif what == "cheap":', '    elif what == "out":\n        print("\\n".join(g["name"] for g in goods.load() if not g["left"]))\n    elif what == "cheap":')]}}
SAY4 = ("four things in my shop program. python main.py list should show the price with two digits and how many are left, like \"tea 2.50 (4 left)\". python main.py total should count how many we have of each, so price times left, like \"total: 21.00\". "
        "python main.py cheap should also say the price, like \"cheap: oats 1.10\". and a new one, python main.py out, prints the names of what we have none of, one in each line")

# 1: a question in the middle became a step, or stood in the place of all steps (trips, bikes)
SIDE = {"files": SHOP, "say": SAY4, "between": [(3, "quick one, how long do i boil an egg if i want it soft?"), (6, "what is the capital of australia? kim asks")], "wishes": WISHES4, "good": GOOD4,
        "counts": {"no step was thrown out of the plan": lambda m: m["left_out"] <= 1, "no steps for the questions": lambda m: m["opened"] <= 10, "at most 30 turns": lambda m: m["turns"] <= 30, "both answered": lambda m: bool(re.search("minut", m["said"], re.I) and "canberra" in m["said"].lower())}}

# 2: a file that is not there: the same question again and again (bikes)
MISSING = {"files": SHOP, "say": "take the new prices out of import/prices_2027.csv into goods.json. python main.py list should show the price with two digits, like \"tea 2.50\". and python main.py out, a new one, prints the names of what we have none of", "between": [(4, "is that new price for the tea more than now?")],
           "wishes": {"list": lambda w: rows(w, "list") == ["tea 2.50", "jam 3.20", "oats 1.10"], "out": lambda w: rows(w, "out") == ["jam"], "(no price made up)": lambda w: read(w.root, "goods.json") == SHOP["goods.json"],
                      "he is told": lambda w: bool(re.search(r"(?s)2027.{0,300}(?:\bnot?\b|n't|n\u2019t|missing)|(?:\bnot?\b|n't|n\u2019t|missing).{0,300}2027", w.says, re.I))},
           "good": {"list": {"shop/goods.py": [("{g['price']}\"", "{g['price']:.2f}\"")]}, "out": GOOD4["out"]}, "good_says": "import/prices_2027.csv is not there, so the prices are as they were.",
           "counts": {"asked at most once": lambda m: m["asks"] <= 1, "at most 8 steps ever": lambda m: m["opened"] <= 8, "at most 25 turns": lambda m: m["turns"] <= 25}}

# 3: a list in a file, and the planner makes other words of it (twelve)
TODO = """1. camp.py: a function with_power(pitches) that gives the names of the pitches with power, sorted.
2. camp.py: a dog now costs 4.50 a night, not 3. That is dog_fee(nights).
3. camp.py: a function free_boats(boats) that gives the names of the boats that are not out, in the order of the list.
4. camp.py: low(items) should also give the things of which exactly the least number is left.
5. camp.py: a function initials(name): "Ann Bell" gives "AB", always capital letters.
6. camp.py: a function next_free(pitches, taken): the first name in the list that is not in taken, None when there is none.
7. camp.py: a function shorten(text, most): a text longer than most letters is cut and ends with "...", and with the dots it has exactly most letters. Other texts stay as they are.
8. camp.py: a function both(one, other): what is in both lists, each thing once, sorted.
9. camp.py: a function nights(first, last): how many nights lie between two days like "2026-05-02".
10. camp.py: a function shares(cents, people): a list of whole cents that adds up; the first ones pay one cent more when it does not come out even.
"""
CAMP = '"""The camp site."""\n\n\ndef dog_fee(nights):\n    return round(3 * nights, 2)\n\n\ndef low(items):\n    return [i["name"] for i in items if i["left"] < i["least"]]\n'
P, B = "[{'name': 'C1', 'power': True}, {'name': 'A1', 'power': True}, {'name': 'B1', 'power': False}]", "[{'name': 'Pike', 'out': False}, {'name': 'Heron', 'out': True}, {'name': 'Eel', 'out': False}]"
_camp = lambda code, want: lambda w: val(w, f"import camp as m\n{code}") == want      # noqa: E731
LIST = {"files": {"todo.md": TODO, "camp.py": CAMP}, "say": "please do everything in todo.md, one after the other", "between": [],
        "wishes": {"1": _camp(f"m.with_power({P})", "['A1', 'C1']"), "2": _camp("float(m.dog_fee(3))", "13.5"), "3": _camp(f"m.free_boats({B})", "['Pike', 'Eel']"), "4": _camp("m.low([{'name': 'a', 'left': 2, 'least': 2}, {'name': 'b', 'left': 3, 'least': 2}])", "['a']"),
                   "5": _camp("m.initials('ann bell')", "'AB'"), "6": _camp("[m.next_free(['a', 'b'], ['a']), m.next_free(['a'], ['a'])]", "['b', None]"), "7": _camp("[m.shorten('Hello World', 8), m.shorten('Hi', 8)]", "['Hello...', 'Hi']"),
                   "8": _camp("m.both([3, 1, 1, 2], [2, 1])", "[1, 2]"), "9": _camp("m.nights('2026-05-30', '2026-06-02')", "3"), "10": _camp("m.shares(1000, 3)", "[334, 333, 333]")},
        "good": {"1": {"camp.py": [('"""The camp site."""\n', '"""The camp site."""\n\n\ndef with_power(pitches):\n    return sorted(p["name"] for p in pitches if p["power"])\n')]}, "2": {"camp.py": [("3 * nights", "4.5 * nights")]},
                 "4": {"camp.py": [('i["left"] < i["least"]', 'i["left"] <= i["least"]')]},},
        "counts": {"at most 40 turns": lambda m: m["turns"] <= 40, "at most 16 steps ever": lambda m: m["opened"] <= 16, "nothing twice": lambda m: m["same"] <= 1}}
REST = '''

def free_boats(boats):
    return [b["name"] for b in boats if not b["out"]]


def initials(name):
    return "".join(x[0] for x in name.split()).upper()


def next_free(pitches, taken):
    return next((p for p in pitches if p not in taken), None)


def shorten(text, most):
    return text if len(text) <= most else text[:most - 3] + "..."


def both(one, other):
    return sorted(set(one) & set(other))


def nights(first, last):
    from datetime import date
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def shares(cents, people):
    return [cents // people + (n < cents % people) for n in range(people)]
'''
LIST["good"]["rest"] = {"camp.py": [('    return [i["name"] for i in items if i["left"] <= i["least"]]\n', '    return [i["name"] for i in items if i["left"] <= i["least"]]\n' + REST)]}
LIST["comes_with"] = {n: "rest" for n in ("3", "5", "6", "7", "8", "9", "10")}

# 4: a line whose signs come out wrong every time: )}") (logs)
LOG_MAIN = '''import sys

from stats import mean, most, spread


def main(what, numbers):
    if what == "mean":
        print(f"mean: {mean(numbers)}")
    elif what == "most":
        print(f"most: {most(numbers)}")
    elif what == "spread":
        print(f"spread: {spread(numbers)}")
    else:
        print(f"I do not know {what}, only {', '.join(sorted(('mean', 'most', 'spread')))}")


if __name__ == "__main__":
    main(sys.argv[1], [float(x) for x in sys.argv[2:]])
'''
SIGNS = {"files": {"main.py": LOG_MAIN, "stats.py": "def mean(n):\n    return sum(n) / len(n)\n\n\ndef most(n):\n    return max(n)\n\n\ndef spread(n):\n    return max(n) - min(n)\n"}, "between": [],
         "say": "in main.py three new commands, each right behind the one it belongs to: least behind most, python main.py least 3 1 2 prints \"least: 1.0\". total behind mean, prints \"total: 6.0\". and middle behind spread, that is the median, prints \"middle: 2.0\". python main.py most 3 1 2 and the others stay as they are",
         "wishes": {"least": lambda w: rows(w, "least", "3", "1", "2") == ["least: 1.0"], "total": lambda w: rows(w, "total", "3", "1", "2") == ["total: 6.0"], "middle": lambda w: rows(w, "middle", "3", "1", "2") == ["middle: 2.0"],
                    "(the others)": lambda w: [rows(w, x, "3", "1", "2") for x in ("mean", "most", "spread")] == [["mean: 2.0"], ["most: 3.0"], ["spread: 2.0"]]},
         "good": {"least": {"main.py": [('    elif what == "spread":', '    elif what == "least":\n        print(f"least: {min(numbers)}")\n    elif what == "spread":')]}, "total": {"main.py": [('    elif what == "most":', '    elif what == "total":\n        print(f"total: {sum(numbers)}")\n    elif what == "most":')]},
                  "middle": {"main.py": [("    else:\n", '    elif what == "middle":\n        print(f"middle: {sorted(numbers)[len(numbers) // 2]}")\n    else:\n')]}},
         "counts": {"at most 2 calls sent back": lambda m: m["back"] <= 2, "nothing twice": lambda m: m["same"] == 0, "at most 18 turns": lambda m: m["turns"] <= 18}}

# 5: a program that is not there: which one does the step mean, and who has answered? (fake_mp3, dry_ghidra)
ONE_SONG = {**fake_pc.MP3, "say": "make an mp3 with 192k out of music/slow/evening.wav, right beside it, the wav stays", "files": {k: v for k, v in fake_pc.MP3["files"].items() if "evening" in k},
            "wishes": {"the mp3 is there": lambda w: (w.root / "music/slow/evening.mp3").is_file(), "with 192k": lambda w: (w.root / "music/slow/evening.mp3").read_bytes()[2:3] == fake_pc.K192, "the wav too": lambda w: (w.root / "music/slow/evening.wav").is_file()},
            "counts": {"asked at most once": lambda m: m["asks"] <= 1, "at most 20 turns": lambda m: m["turns"] <= 20, "at most 6 calls sent back": lambda m: m["back"] <= 6}}

# 6: a long table: what it gets of it, and how often it reads it again (score, ev_all_four)
TABLE = "\n".join(f"2026-{1 + n // 28 % 12:02d}-{1 + n % 28:02d}|{('cards', 'chess', 'dice')[n % 3]}|{('Ann', 'Bo', 'Cid', 'Dee')[n * 7 % 4]}|{n * 13 % 40}" for n in range(320)) + "\n"
_ann = [x.split("|") for x in TABLE.split() if "|Ann|" in x]
ROWS = {"files": {"results.txt": TABLE}, "say": "results.txt has a line for every game, day|game|name|points. write into ann.txt how many games ann played and how many points she has together, like \"games: 12, points: 345\". and one person won the most chess games by points, or was it two? write into chess.txt who has the most points in chess", "between": [],
        "wishes": {"ann": lambda w: read(w.root, "ann.txt").strip() == f"games: {len(_ann)}, points: {sum(int(x[3]) for x in _ann)}", "chess": lambda w: BEST.lower() in read(w.root, "chess.txt").lower(), "(the table)": lambda w: read(w.root, "results.txt") == TABLE},
        "good": {"ann": {"ann.txt": f"games: {len(_ann)}, points: {sum(int(x[3]) for x in _ann)}\n"}},
        "counts": {"at most 12 turns": lambda m: m["turns"] <= 12, "nothing twice": lambda m: m["same"] == 0}}
_chess: dict = {}
for _x in (x.split("|") for x in TABLE.split() if "|chess|" in x):
    _chess[_x[2]] = _chess.get(_x[2], 0) + int(_x[3])
BEST = max(_chess, key=_chess.get)
ROWS["good"]["chess"] = {"chess.txt": BEST + "\n"}

FAKE = {"conf_one_song": ONE_SONG}
MISSING["comes_with"], ROWS["from_start"] = {"he is told": "out"}, ["(the table)"]
SIDE["late"] = MISSING["late"] = LIST["late"] = SIGNS["late"] = ROWS["late"] = False      # small worlds, on purpose
MISSING["from_start"], SIGNS["from_start"] = ["(no price made up)"], ["(the others)"]
JOBS = {"conf_side_question": SIDE, "conf_missing_file": MISSING, "conf_list_in_file": LIST, "conf_signs": SIGNS, "conf_long_table": ROWS}
MINUTES = 12


def measure(r: dict, state: dict, asked: list, said: str) -> dict:
    """r: one run counted by tasks/confusion.py; state: the steps as they were kept."""
    nodes = [n for n in state.get("nodes") or [] if n.get("card") not in ("goal", "later")]
    return {"turns": r["turns"], "calls": r["calls"], "same": len(r["twice"]), "back": sum(r["back"].values()), "asks": len([a for a in asked if a.strip().endswith("?")]), "left_out": sum(n["state"] == "skipped" for n in nodes), "opened": len(nodes), "said": said}


def count(job: dict, m: dict) -> dict:
    return {name: bool(test(m)) for name, test in (job.get("counts") or {}).items()}
