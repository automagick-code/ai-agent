"""CODING jobs of two to four steps (tasks/lang_code.py has mostly single ones). The user, 12-24: a change may be right and not mend it yet, because it is one step of several. So in some of these the first right change shows no difference at all.
Inbox: {"do": "compose", "set": "lang", "part": "steps", "only": [..]}; part "steps_both" = with and without the extra code tools. The language knows nothing about these jobs."""
from __future__ import annotations

from pathlib import Path

from tasks import lang_code
from tasks.lang_code import out_of, same, swap, tests_pass, value

# 1 two faults on one road: the first hides the second. After the first change the result is still wrong, in another way or in the same
PAY = {
    "pay.py": '''"""Wages of the month. python pay.py hours.csv"""
import sys

from book import hours_of
from rates import wage


def main(path):
    for name, hours in sorted(hours_of(path).items()):
        print(f"{name}: {wage(name, hours):.2f}")


if __name__ == "__main__":
    main(sys.argv[1])
''',
    "book.py": '''import csv


def hours_of(path):
    """name -> all hours of the month"""
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            out[row["name"]] = float(row["hours"])
    return out
''',
    "rates.py": '''RATE = {"Ann": 20.0, "Bo": 18.0}
LIMIT = 160                                           # what is above that is paid with a quarter more


def wage(name, hours):
    normal = min(hours, LIMIT)
    more = max(0, hours - LIMIT)
    return RATE[name] * normal + RATE[name] * more
''',
    "hours.csv": "name,hours\nAnn,100\nAnn,80\nBo,150\n",
}
# 2 the same fault in the writer and in the reader: either change alone shows nothing or makes it worse
NOTES = {
    "notes.py": '''"""Notes. python notes.py add TITLE TEXT | show TITLE"""
import sys

import disk


def main(args):
    if args[0] == "add":
        disk.save(args[1], args[2])
        print("saved")
    elif args[0] == "show":
        print(disk.load().get(args[1], "no such note"))


if __name__ == "__main__":
    main(sys.argv[1:])
''',
    "disk.py": '''from pathlib import Path

FILE = Path("notes.txt")


def save(title, text):
    with FILE.open("a", encoding="utf-8") as f:
        f.write(title.split(":")[0] + ":" + text + "\\n")


def load():
    out = {}
    for line in FILE.read_text(encoding="utf-8").splitlines() if FILE.exists() else []:
        title, text = line.split(":")[:2]
        out[title] = text
    return out
''',
}
# 3 a value has to go through three layers: each change alone shows nothing
SHOP = {
    "shop.py": '''"""The shop. python shop.py order ITEM COUNT | list"""
import sys

from store import orders


def main(args):
    if args[:1] == ["order"]:
        orders.add(args[1], int(args[2]))
        print("ordered")
    elif args[:1] == ["list"]:
        for line in orders.lines():
            print(line)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
''',
    "store/__init__.py": "",
    "store/orders.py": '''from store import box


def add(item, count):
    rows = box.read()
    rows.append({"item": item, "count": count})
    box.write(rows)


def lines():
    return [f"{r['count']} x {r['item']}" for r in box.read()]
''',
    "store/box.py": '''import json
from pathlib import Path

FILE = Path("orders.json")
FIELDS = ("item", "count")


def read():
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else []


def write(rows):
    FILE.write_text(json.dumps([{k: r[k] for k in FIELDS} for r in rows]), encoding="utf-8")
''',
    "orders.json": '[{"item": "tea", "count": 2}]',
}
# 4 three small faults that three tests show
TEXTS = {
    "texts.py": '''"""Small helpers for texts."""


def words(text):
    return text.split(" ")


def short(text, most):
    """At most so many characters, "..." included."""
    return text if len(text) <= most else text[:most] + "..."


def title(text):
    """Every word begins with a capital letter, the rest stays."""
    return text.title()
''',
    "tests/test_texts.py": '''import unittest

from texts import short, title, words


class Texts(unittest.TestCase):
    def test_words(self):
        self.assertEqual(words("a  b c"), ["a", "b", "c"])

    def test_short(self):
        self.assertEqual(short("abcdefgh", 6), "abc...")
        self.assertEqual(short("abc", 6), "abc")

    def test_title(self):
        self.assertEqual(title("tom's old PC"), "Tom's Old PC")
''',
}
# 5 it stops at three places, one after the other
IMPORT = {
    "load.py": '''"""Reads the members. python load.py members.csv"""
import csv
import sys


def member(row):
    return {"name": row["name"].strip(), "age": int(row["age"]), "city": row["city"].strip(), "since": int(row["since"].split(".")[2])}


def main(path):
    with open(path, encoding="utf-8", newline="") as f:
        rows = [member(r) for r in csv.DictReader(f)]
    print(len(rows), "members, the longest since", min(r["since"] for r in rows if r["since"]))


if __name__ == "__main__":
    main(sys.argv[1])
''',
    "members.csv": "name,age,city,since\nAnn,34,Ulm,01.02.2019\nBo,,Bonn,03.04.2021\nCem,51,Kiel,\nDora,28\n",
}


def _show(w):
    out_of(w.root, "notes.py", "add", "tuesday: call", "at 10:30: Bo")
    return out_of(w.root, "notes.py", "show", "tuesday: call").strip()


def _again(w):
    out_of(w.root, "notes.py", "add", "milk", "two")
    return out_of(w.root, "notes.py", "show", "milk").strip()


def _shop(w):
    out_of(w.root, "shop.py", "order", "bread", "1", "tomorrow please")
    out_of(w.root, "shop.py", "order", "milk", "3")
    return out_of(w.root, "shop.py", "list").strip().split("\n")


JOBS = {
    "two_on_a_road": ("fix", "ann worked 180 hours and gets much too little. what is above 160 hours is paid with a quarter more. python pay.py hours.csv", PAY,
                      lambda w, out: {"ann": "Ann: 3700.00" in (said := out_of(w.root, "pay.py", "hours.csv")), "bo": "Bo: 2700.00" in said},
                      {**swap("book.py", ('out[row["name"]] = float(row["hours"])', 'out[row["name"]] = out.get(row["name"], 0) + float(row["hours"])')), **swap("rates.py", ("RATE[name] * more", "RATE[name] * more * 1.25"))}),
    "both_sides": ("fix", "when a title or a text of a note has a : in it, the note comes back cut off. notes.py add \"tuesday: call\" \"at 10:30: Bo\" and then show \"tuesday: call\" must give at 10:30: Bo", NOTES,
                   lambda w, out: {"with a colon": _show(w) == "at 10:30: Bo", "a plain one": _again(w) == "two"},
                   swap("disk.py", ('title.split(":")[0] + ":" + text + "\\n"', 'title + "\\t" + text + "\\n"'), ('title, text = line.split(":")[:2]', 'title, text = line.split("\\t", 1)'))),
    "three_layers": ("feature", "an order can have a note: python shop.py order bread 1 \"tomorrow please\". the list then shows it behind the item: 1 x bread (tomorrow please). orders without a note look as before", SHOP,
                     lambda w, out: {"the orders are as they were": same(w, "orders.json"), "old, with, without": _shop(w) == ["2 x tea", "1 x bread (tomorrow please)", "3 x milk"]},
                     {**swap("shop.py", ("orders.add(args[1], int(args[2]))", "orders.add(args[1], int(args[2]), \" \".join(args[3:]))")),
                      **swap("store/orders.py", ("def add(item, count):", "def add(item, count, note=\"\"):"), ('"count": count})', '"count": count, "note": note})'), ("{r['item']}\"", "{r['item']}\" + (f\" ({r['note']})\" if r.get(\"note\") else \"\")")),
                      **swap("store/box.py", ('FIELDS = ("item", "count")', 'FIELDS = ("item", "count", "note")'), ("{k: r[k] for k in FIELDS}", "{k: r[k] for k in FIELDS if k in r}"))}),
    "three_tests": ("fix", "three tests fail, make the program right", TEXTS,
                    lambda w, out: {"the tests pass": tests_pass(w.root), "the old tests stand": all(x in (w.root / "tests/test_texts.py").read_text(encoding="utf-8") for x in ('["a", "b", "c"]', '"abc..."', '"Tom\'s Old PC"')),
                                    "short": value(w.root, "from texts import short\nshort('abcdefghij', 9)") == "'abcdef...'"},
                    swap("texts.py", ('text.split(" ")', "text.split()"), ('text[:most] + "..."', 'text[:most - 3] + "..."'), ("text.title()", '" ".join(w[:1].upper() + w[1:] for w in text.split(" "))'))),
    "stops_three_times": ("fix", "python load.py members.csv crashes. some members have no age, no city or no date, they are members all the same", IMPORT,
                          lambda w, out: {"all four": "4 members, the longest since 2019" in out_of(w.root, "load.py", "members.csv"), "the list is as it was": same(w, "members.csv")},
                          swap("load.py", ('int(row["age"])', 'int(row["age"] or 0)'), ('row["city"].strip()', '(row["city"] or "").strip()'), ('int(row["since"].split(".")[2])', 'int(row["since"].split(".")[2]) if row["since"] else 0'))),
}


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1, helpers=True) -> list[dict]:
    return lang_code.play(app, ask, out, only, stop, use, times, helpers, JOBS, "Coding in several steps, real model")
