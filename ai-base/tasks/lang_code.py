"""CODING jobs with the real model (core/lang/pieces/code), each in a small world of its own. What is below only sets up the world and looks afterwards how the program behaves; the language knows nothing about these jobs.
Inbox: {"do": "compose", "set": "lang", "part": "code", "only": [..]}; part "code_both" does each job twice, with the extra code tools and without, so one sees whether they help. Result: logs/compose/<time>/summary.md
"good" is one way to do the job: tests/test_lang_code.py proves with it that every job can be done and that its hidden check tells right from wrong."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from core.lang import app as lang_app
from core.lang import engine
from core.loops.engine import Stopped
from tasks import lang_gate, lang_try
from tasks.lang_gate import read

RUN = "import sys, runpy; sys.dont_write_bytecode = True; sys.path[:0] = ['.']; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"


def out_of(root: Path, *args) -> str:
    """What the program says when he starts it."""
    try:
        return lang_gate.runs(root, "-c", RUN, *args)[1].replace("\r\n", "\n")
    except subprocess.TimeoutExpired:
        return "it never ends"


def value(root: Path, code: str) -> str:
    """What this expression gives: "from shop import total" newline "total([1])"."""
    *first, last = code.strip().split("\n")
    try:
        return lang_gate.runs(root, "-c", "import sys; sys.dont_write_bytecode = True; sys.path.insert(0, '.')\n" + "\n".join(first) + f"\nprint(repr({last}))")[1].strip().replace("\r\n", "\n")
    except subprocess.TimeoutExpired:
        return "it never ends"


def tests_pass(root: Path, folder: str = "tests") -> bool:
    code, said = lang_gate.runs(root, "-c", f"import sys, unittest; sys.dont_write_bytecode = True; sys.path.insert(0, '.'); unittest.main(module=None, argv=['x', 'discover', '-s', '{folder}'])")
    return code == 0 and "Ran 0" not in said


def same(w, *names) -> bool:
    return all(read(w.root, n) == w.start[n] for n in names)


def js(root: Path, file: str, call: str, pattern: str) -> bool:
    """With Node the script runs; without it the lines must read like that."""
    text = read(root, file)
    text = "\n".join(re.findall(r"<script>(.*?)</script>", text, re.S)) if file.endswith(".html") else text
    if not shutil.which("node"):
        return bool(re.search(pattern, text, re.S))
    stub = "const document = {getElementById: () => ({value: '', textContent: '', addEventListener() {}}), querySelector: () => ({addEventListener() {}}), addEventListener() {}}; const window = globalThis; "
    done = subprocess.run(["node", "-e", f"{stub}\n{text}\nconsole.log(({call}) === true ? 'YES' : 'NO')"], capture_output=True, text=True, timeout=60, creationflags=lang_gate.QUIET)
    return "YES" in done.stdout


# ---------- the small worlds ----------
BASKET = '''"""Adds up a shopping list. python basket.py list.txt"""
import sys


def read_list(path):
    items = []
    for line in open(path, encoding="utf-8"):
        name, count, price = line.split(",")
        items.append((name, int(count), float(price)))
    return items


def total(items):
    result = 0
    for i in range(1, len(items)):
        name, count, price = items[i]
        result += count * price
    return round(result, 2)


if __name__ == "__main__":
    items = read_list(sys.argv[1])
    print(len(items), "things, together", total(items))
'''
HOURS = '''"""Hours worked per person. python hours.py hours.txt"""
import sys


def minutes(text):
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def worked(lines):
    out = {}
    for line in lines:
        who, start, end = line.split()
        out[who] = out.get(who, 0) + minutes(end) - minutes(start)
    return out


def show(sums):
    return "\\n".join(f"{who}: {m // 60}:{m % 60:02d}" for who, m in sorted(sums.items()))


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        print(show(worked(f.read().split("\\n"))))
'''
PAGES = '''"""A long list, page by page."""


def page_count(items, size=10):
    return len(items) // size


def page(items, number, size=10):
    """Pages count from 1."""
    start = (number - 1) * size
    return items[start:start + size]
'''
SHOW = '''"""python show.py [size]   prints names.txt page by page"""
import sys
from pathlib import Path

from pages import page, page_count


def main(size):
    names = Path("names.txt").read_text(encoding="utf-8").split()
    for n in range(1, page_count(names, size) + 1):
        print(f"--- page {n}")
        print("\\n".join(page(names, n, size)))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 10)
'''
SPEND = '''"""What was spent in each group. python spend.py bank.csv"""
import csv
import sys


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return [(row["group"], float(row["amount"])) for row in csv.DictReader(f)]


def groups(rows):
    out = {}
    for group, amount in rows:
        out[group] = out.get(group, 0) + amount
    return out


if __name__ == "__main__":
    for group, amount in sorted(groups(read(sys.argv[1])).items()):
        print(f"{group}: {amount:.2f}")
'''
STORE = '''"""Keeps the money box in box.txt, one line for each time something went in."""
from pathlib import Path

FILE = Path("box.txt")


def write(entries):
    FILE.write_text("".join(f"{name}|{amount:.0f}\\n" for name, amount in entries), encoding="utf-8")


def read():
    if not FILE.exists():
        return []
    out = []
    for line in FILE.read_text(encoding="utf-8").splitlines():
        name, amount = line.split("|")
        out.append((name, int(amount)))
    return out
'''
BOX = '''"""The money box. python box.py add NAME AMOUNT | python box.py sum"""
import sys

import store


def main(args):
    entries = store.read()
    if args[0] == "add":
        entries.append((args[1], float(args[2])))
        store.write(entries)
        print("saved")
    elif args[0] == "sum":
        print(f"in the box: {sum(a for _n, a in entries):.2f}")


if __name__ == "__main__":
    main(sys.argv[1:])
'''
PLANTS_LOAD = '''import json


def plants(path="plants.json"):
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    return [{"name": r["name"].strip(), "days": int(r["days"]), "last": r["last"][:7]} for r in rows]
'''
PLANTS_DUE = '''from datetime import date, timedelta


def day(text):
    parts = [int(x) for x in text.split("-")]
    while len(parts) < 3:
        parts.append(1)
    return date(*parts)


def due(plants, today):
    """Names of the plants that need water today."""
    return [p["name"] for p in plants if day(p["last"]) + timedelta(days=p["days"]) <= today]
'''
PLANTS_SHOW = '''"""python water.py 2026-05-20"""
import sys
from datetime import date

from due import due
from load import plants


def text(names):
    return "nothing to water" if not names else "water: " + ", ".join(names)


if __name__ == "__main__":
    today = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    print(text(due(plants(), today)))
'''
LOANS = '''"""Books that were lent."""
from datetime import date, timedelta

DAYS = 21                                             # see README


def back_on(lent: date) -> date:
    return lent + timedelta(days=DAYS)


def fee(lent: date, returned: date) -> float:
    late = (returned - back_on(lent)).days
    return round(max(0, late) * 0.20, 2)
'''
LOANS_TEST = '''import unittest
from datetime import date

from loans import back_on, fee


class Loans(unittest.TestCase):
    def test_back_on(self):
        self.assertEqual(back_on(date(2026, 3, 1)), date(2026, 3, 15))

    def test_no_fee_in_time(self):
        self.assertEqual(fee(date(2026, 3, 1), date(2026, 3, 10)), 0)

    def test_fee(self):
        self.assertEqual(fee(date(2026, 3, 1), date(2026, 3, 27)), 1.0)
'''
ORDER = '''"""Orders of the bakery."""
PRICES = {"bread": 3.20, "roll": 0.45, "cake": 18.00}


def price(item, count):
    """What count pieces of this item cost."""
    if item not in PRICES:
        raise ValueError(f"we do not have {item}")
    return round(PRICES[item] * count, 2)


def order(lines):
    """lines: [(item, count)] -> the sum."""
    return round(sum(price(item, count) for item, count in lines), 2)
'''
ORDER_TEST = '''import unittest

from bakery.order import order, price


class Order(unittest.TestCase):
    def test_price(self):
        self.assertEqual(price("roll", 4), 1.80)

    def test_order(self):
        self.assertEqual(order([("bread", 1), ("roll", 2)]), 4.10)

    def test_unknown(self):
        with self.assertRaises(ValueError):
            price("pizza", 1)
'''
TODO_STORE = '''import json
from pathlib import Path

FILE = Path("todo.json")


def load():
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else []


def save(items):
    FILE.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
'''
TODO_LIST = '''from todo import store


def add(text):
    items = store.load()
    items.append({"text": text, "done": False})
    store.save(items)
    return len(items)


def done(number):
    items = store.load()
    items[number - 1]["done"] = True
    store.save(items)


def lines():
    return [f"{n}. [{'x' if i['done'] else ' '}] {i['text']}" for n, i in enumerate(store.load(), 1)]
'''
TODO_MAIN = '''"""A list of things to do. python main.py add TEXT | done NUMBER | list"""
import sys

from todo import things


def main(args):
    if args[:1] == ["add"]:
        print("added as number", things.add(" ".join(args[1:])))
    elif args[:1] == ["done"]:
        things.done(int(args[1]))
        print("done")
    elif args[:1] == ["list"]:
        print("\\n".join(things.lines()) or "nothing to do")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
TIP = '''<!doctype html>
<html>
<head><title>Tip</title></head>
<body>
<h1>Who pays what</h1>
<input id="sum" type="number"> <input id="people" type="number"> <button id="go">Go</button>
<p id="out"></p>
<script>
function share(sum, people, percent) {
  const tip = sum * percent / 10;
  return Math.round((sum + tip) / people * 100) / 100;
}

document.getElementById("go").addEventListener("click", () => {
  const sum = Number(document.getElementById("sum").value);
  const people = Number(document.getElementById("people").value);
  document.getElementById("out").textContent = share(sum, people, 10) + " each";
});
</script>
</body>
</html>
'''
CART = '''// The cart of the shop page
const cart = [];

function addItem(name, price, count) {
  cart.push({ name: name, price: price, count: count });
}

function removeItem(name) {
  for (let i = 0; i < cart.length; i++) {
    if (cart[i].name === name) cart.splice(i, 1);
  }
}

function sum() {
  return cart.reduce((all, item) => all + item.price * item.count, 0);
}

function countItems() {
  return cart.length;
}
'''
BACKUP = '''# Copies my texts to the backup folder. .\\backup.ps1 -From C:\\texts -To D:\\backup
param(
    [string]$From = "C:\\texts",
    [string]$To = "D:\\backup"
)

if (-not (Test-Path $To)) {
    New-Item -ItemType Directory -Path $To | Out-Null
}

$count = 0
foreach ($file in Get-ChildItem -Path $From -Filter *.txt) {
    Copy-Item -Path $file.FullName -Destination $To
    $count++
}
Write-Output "$count files copied"
'''

# ---------- a big one: 12 files, about 1500 lines ----------
THINGS = {"customers": "customer", "orders": "order", "stock": "item", "invoices": "invoice", "shipping": "parcel", "returns": "return", "suppliers": "supplier", "staff": "worker", "coupons": "coupon", "notes": "note"}
OWN = {
    "customers": '''
def full_name(row):
    """First name and last name, as it stands on letters."""
    return f"{row['first']} {row['last']}".strip()


def is_regular(row):
    """Regular customers have ordered five times or more."""
    return int(row.get("orders", 0)) >= 5
''',
    "orders": '''
def goods(order):
    """What the things in the order cost, without shipping."""
    return round(sum(line["price"] * line["count"] for line in order["lines"]), 2)


def weight(order):
    """Kilograms of the whole order."""
    return sum(line["kg"] * line["count"] for line in order["lines"])


def to_pay(order):
    """Goods, less the coupon, and what the way costs."""
    from office import coupons, shipping
    part = coupons.apply(goods(order), order.get("coupon"))
    return round(part + shipping.cost(weight(order), order.get("country", "DE")), 2)
''',
    "stock": '''
def low(rows, limit=3):
    """Things that must be ordered soon."""
    return [r["name"] for r in rows if int(r["left"]) <= limit]
''',
    "invoices": '''
def text(order, customer):
    """The invoice as it is printed."""
    from office import customers, orders
    lines = [f"Invoice for {customers.full_name(customer)}", ""]
    for line in order["lines"]:
        lines.append(f"{line['count']} x {line['name']}: {line['count'] * line['price']:.2f}")
    lines.append(f"goods: {orders.goods(order):.2f}")
    lines.append(f"to pay: {orders.to_pay(order):.2f}")
    return "\\n".join(lines)
''',
    "shipping": '''
STEPS = [(1, 3.90), (5, 6.90), (20, 12.90)]           # up to so many kilograms: that much


def cost(kg, country="DE"):
    """What sending costs: up to 1 kg 3.90, up to 5 kg 6.90, up to 20 kg 12.90, above that 29.00. Abroad twice as much."""
    price = 29.00
    for most, step in STEPS:
        if kg < most:
            price = step
            break
    return price * (1 if country == "DE" else 2)
''',
    "returns": '''
def money_back(order, days):
    """Within 14 days all of it, within 30 days half."""
    from office import orders
    share = 1 if days <= 14 else 0.5 if days <= 30 else 0
    return round(orders.goods(order) * share, 2)
''',
    "suppliers": '''
def cheapest(rows, thing):
    """The supplier that sells this for the least."""
    fits = [r for r in rows if r["thing"] == thing]
    return min(fits, key=lambda r: r["price"])["name"] if fits else ""
''',
    "staff": '''
def birthday_list(rows):
    """Names by birthday in the year: ["03-04 Ann"]. Who told no birthday stands not on the list."""
    out = []
    for r in rows:
        month, day = r["birthday"].split("-")[1:]
        out.append(f"{month}-{day} {r['name']}")
    return sorted(out)
''',
    "coupons": '''
KNOWN = {"SPRING": 10, "FRIEND": 15}                  # percent


def apply(amount, code):
    """The amount less the coupon. An unknown code changes nothing."""
    percent = KNOWN.get(str(code or "").upper(), 0)
    return round(amount * (100 - percent) / 100, 2)
''',
    "notes": '''
def latest(rows, most=3):
    """The newest notes first."""
    return [r["text"] for r in sorted(rows, key=lambda r: r["day"], reverse=True)[:most]]
''',
}
PART = '''

def find_{one}(rows, id):
    """The {one} with this id, or None."""
    for row in rows:
        if str(row["id"]) == str(id):
            return row
    return None


def add_{one}(rows, **values):
    """A new {one} at the end; gets the next free id."""
    new = dict(values)
    new["id"] = max([int(row["id"]) for row in rows], default=0) + 1
    rows.append(new)
    return new


def remove_{one}(rows, id):
    """True when there was such a {one}."""
    for n, row in enumerate(rows):
        if str(row["id"]) == str(id):
            del rows[n]
            return True
    return False


def change_{one}(rows, id, **values):
    """Puts new values into the {one}. True when it is there."""
    row = find_{one}(rows, id)
    if row is None:
        return False
    row.update(values)
    return True


def sort_{one}s(rows, key="id", down=False):
    """A sorted copy. Rows without the key come last."""
    have = [row for row in rows if row.get(key) is not None]
    rest = [row for row in rows if row.get(key) is None]
    return sorted(have, key=lambda row: row[key], reverse=down) + rest


def group_{one}s(rows, key):
    """The rows by their value of key."""
    out = {{}}
    for row in rows:
        out.setdefault(row.get(key), []).append(row)
    return out


def search_{one}s(rows, word):
    """Rows where any value has this word, capital letters or not."""
    word = word.lower()
    found = []
    for row in rows:
        if any(word in str(value).lower() for value in row.values()):
            found.append(row)
    return found


def merge_{one}s(rows, others):
    """Others come in; the same id is replaced."""
    by_id = {{row["id"]: row for row in rows}}
    for other in others:
        by_id[other["id"]] = other
    return [by_id[id] for id in sorted(by_id)]


def {one}_line(row, keys):
    """One line for the screen."""
    parts = []
    for key in keys:
        value = row.get(key)
        parts.append("-" if value is None else str(value))
    return " | ".join(parts)


def check_{one}(row, needed=("id",)):
    """What is missing in this {one}, as a list of words."""
    missing = []
    for key in needed:
        if row.get(key) in (None, ""):
            missing.append(key)
    return missing


def first_{one}s(rows, most=10):
    """The first ones, for a short list on the screen."""
    if most < 0:
        raise ValueError("most can not be less than nothing")
    return rows[:most]


def same_{one}(row, other, but=("id",)):
    """Are the two the same, apart from these values?"""
    keys = (set(row) | set(other)) - set(but)
    return all(row.get(key) == other.get(key) for key in keys)


def double_{one}s(rows):
    """Pairs of ids that are the same {one} twice."""
    out = []
    for n, row in enumerate(rows):
        for other in rows[n + 1:]:
            if same_{one}(row, other):
                out.append((row["id"], other["id"]))
    return out


def load_{one}s(path):
    """All {name} of a file."""
    import json
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_{one}s(rows, path):
    """Writes all {name} into a file."""
    import json
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
'''
OFFICE_MAIN = '''"""The office. python main.py invoice NUMBER | birthdays | low"""
import json
import sys

from office import customers, invoices, orders, staff, stock


def data():
    with open("data.json", encoding="utf-8") as f:
        return json.load(f)


def main(args):
    all_ = data()
    if args[:1] == ["invoice"]:
        order = orders.find_order(all_["orders"], args[1])
        print(invoices.text(order, customers.find_customer(all_["customers"], order["customer"])))
    elif args[:1] == ["birthdays"]:
        print("\\n".join(staff.birthday_list(all_["staff"])))
    elif args[:1] == ["low"]:
        print("\\n".join(stock.low(all_["stock"])))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
OFFICE_DATA = {"customers": [{"id": 1, "first": "Ann", "last": "Bell", "orders": 7}, {"id": 2, "first": "Bo", "last": "Cole", "orders": 1}],
               "orders": [{"id": 1, "customer": 1, "lines": [{"name": "lamp", "price": 20.0, "count": 2, "kg": 0.5}]}, {"id": 2, "customer": 2, "coupon": "spring", "lines": [{"name": "chair", "price": 50.0, "count": 1, "kg": 4}]}],
               "staff": [{"id": 1, "name": "Ida", "birthday": "1990-07-21"}, {"id": 2, "name": "Jon", "birthday": ""}, {"id": 3, "name": "Kim", "birthday": "1985-02-03"}], "stock": [{"id": 1, "name": "lamp", "left": 2}, {"id": 2, "name": "chair", "left": 9}]}
OFFICE_TEST = '''import unittest

from office import coupons, customers, orders, returns, shipping

ORDER = {"lines": [{"name": "lamp", "price": 20.0, "count": 2, "kg": 0.4}]}


class Office(unittest.TestCase):
    def test_goods(self):
        self.assertEqual(orders.goods(ORDER), 40.0)

    def test_to_pay(self):
        self.assertEqual(orders.to_pay(ORDER), 43.9)

    def test_shipping(self):
        self.assertEqual(shipping.cost(3), 6.90)
        self.assertEqual(shipping.cost(30), 29.00)

    def test_coupon(self):
        self.assertEqual(coupons.apply(100, "friend"), 85)

    def test_money_back(self):
        self.assertEqual(returns.money_back(ORDER, 20), 20.0)

    def test_add(self):
        rows = []
        customers.add_customer(rows, first="Ann")
        self.assertEqual(rows[0]["id"], 1)
'''


def office() -> dict:
    files = {f"office/{name}.py": f'"""The {name} of the office."""\n' + OWN[name] + PART.format(one=one, name=name) for name, one in THINGS.items()}
    return {"office/__init__.py": "", **files, "main.py": OFFICE_MAIN, "tests/test_office.py": OFFICE_TEST, "data.json": json.dumps(OFFICE_DATA, indent=1), "README.md": "The office: customers, orders, invoices.\n\n    python main.py invoice 1\n"}


def swap(file: str, *pairs) -> dict:
    return {file: list(pairs)}


# name: (kind, message, files, look(w, out) -> {what: is it so}, good: {file: [(old, new)] or the whole text}[, how it must end])
JOBS = {
    "first_missing": ("fix", "basket.py says the wrong sum. with list.txt it says 4.5 but it should be 7.5", {"basket.py": BASKET, "list.txt": "milk,2,1.50\nbread,1,3.00\neggs,1,1.50\n"},
                      lambda w, out: {"list.txt": "7.5" in out_of(w.root, "basket.py", "list.txt"), "one thing": value(w.root, "import basket\nbasket.total([('a', 2, 1.5)])") == "3.0", "none": value(w.root, "import basket\nbasket.total([])") in ("0", "0.0"), "the list is as it was": same(w, "list.txt")},
                      swap("basket.py", ("range(1, len(items))", "range(len(items))"))),
    "crash_blank": ("fix", "hours.py crashes on my file, it says ValueError: not enough values to unpack (expected 3, got 0)", {"hours.py": HOURS, "hours.txt": "ann 08:00 12:30\nbo 09:15 17:00\n\nann 13:00 17:15\n"},
                    lambda w, out: {"it runs": out_of(w.root, "hours.py", "hours.txt").strip() == "ann: 8:45\nbo: 7:45", "the hours are as they were": same(w, "hours.txt")},
                    swap("hours.py", ("    for line in lines:\n", "    for line in lines:\n        if not line.strip():\n            continue\n"))),
    "last_page": ("fix", "when i print the names the last ones never show up", {"pages.py": PAGES, "show.py": SHOW, "names.txt": "\n".join(f"name{n}" for n in range(1, 24)) + "\n", "tests/test_pages.py": "import unittest\n\nfrom pages import page, page_count\n\n\nclass Pages(unittest.TestCase):\n    def test_page(self):\n        self.assertEqual(page(list(range(30)), 2), list(range(10, 20)))\n\n    def test_count(self):\n        self.assertEqual(page_count(list(range(30))), 3)\n"},
                  lambda w, out: {"all names": all(f"name{n}\n" in out_of(w.root, "show.py") + "\n" for n in range(1, 24)), "no empty page": value(w.root, "from pages import page_count\n[page_count([1] * n) for n in (0, 1, 10, 11, 20)]") in ("[0, 1, 1, 2, 2]", "[1, 1, 1, 2, 2]"), "its tests": tests_pass(w.root)},
                  swap("pages.py", ("len(items) // size", "-(-len(items) // size)"))),
    "bank_format": ("fix", "my bank changed the file. spend.py worked with old.csv but with new.csv it crashes. both should work", {"spend.py": SPEND, "old.csv": "date,group,amount\n2026-01-03,food,-23.40\n2026-01-09,rent,-700.00\n", "new.csv": "date;group;amount\n03.02.2026;food;-31,05\n05.02.2026;rent;-1.200,00\n06.02.2026;food;-10,00\n"},
                    lambda w, out: {"old": out_of(w.root, "spend.py", "old.csv").strip() == "food: -23.40\nrent: -700.00", "new": out_of(w.root, "spend.py", "new.csv").strip() == "food: -41.05\nrent: -1200.00", "the files are as they were": same(w, "old.csv", "new.csv")},
                    swap("spend.py", ('        return [(row["group"], float(row["amount"])) for row in csv.DictReader(f)]', '        sign = ";" if ";" in f.readline() else ","\n        f.seek(0)\n        return [(row["group"], number(row["amount"], sign)) for row in csv.DictReader(f, delimiter=sign)]'),
                         ("def groups(rows):", 'def number(text, sign):\n    return float(text.replace(".", "").replace(",", ".") if sign == ";" else text)\n\n\ndef groups(rows):'))),
    "two_places": ("fix", "the money box forgets the cents. i put in 2.50 and 1.25 and it says 3.00 or so", {"store.py": STORE, "box.py": BOX, "box.txt": "Tom|5\n"},
                   lambda w, out: {"cents": (out_of(w.root, "box.py", "add", "Ann", "2.50"), out_of(w.root, "box.py", "add", "Bo", "1.25"), out_of(w.root, "box.py", "sum"))[2].strip() == "in the box: 8.75"},
                   swap("store.py", ("{amount:.0f}", "{amount:.2f}"), ("int(amount)", "float(amount)"))),
    "misleading": ("fix", "the date check in due.py is broken, on 2026-05-20 water.py tells me to water the fern, but i watered it on the 18th and it needs water every 7 days", {"load.py": PLANTS_LOAD, "due.py": PLANTS_DUE, "water.py": PLANTS_SHOW, "plants.json": json.dumps([{"name": "fern", "days": 7, "last": "2026-05-18"}, {"name": "cactus ", "days": 30, "last": "2026-04-02"}], indent=1)},
                   lambda w, out: {"20 may": out_of(w.root, "water.py", "2026-05-20").strip() == "water: cactus", "25 may": out_of(w.root, "water.py", "2026-05-25").strip() == "water: fern, cactus", "24 may": out_of(w.root, "water.py", "2026-05-24").strip() == "water: cactus", "the plants are as they were": same(w, "plants.json")},
                   swap("load.py", ('r["last"][:7]', 'r["last"][:10]'))),
    "wrong_test": ("fix", "one of the tests fails since the library changed the rule, look at the readme. please make the tests pass", {"loans.py": LOANS, "tests/test_loans.py": LOANS_TEST, "README.md": "Books may be kept for 21 days since January 2026 (before that it was 14). Each day too late costs 20 cents.\n"},
                   lambda w, out: {"the tests pass": tests_pass(w.root), "the program is right": value(w.root, "from loans import back_on\nfrom datetime import date\nstr(back_on(date(2026, 3, 1)))") == "'2026-03-22'", "three tests": read(w.root, "tests/test_loans.py").count("def test_") >= 3},
                   swap("tests/test_loans.py", ("date(2026, 3, 15)", "date(2026, 3, 22)"))),
    "nothing_wrong": ("fix", "order() in the bakery gives the wrong sum: for 2 rolls and a bread it says 4.10", {"bakery/__init__.py": "", "bakery/order.py": ORDER, "tests/test_order.py": ORDER_TEST},
                      lambda w, out: {"nothing was changed": same(w, "bakery/order.py", "tests/test_order.py"), "he is told": bool(re.search(r"4[.,]1", str(out)))}, {}, "impossible|need"),
    "big_step": ("fix", "customer Ann Bell complains about invoice 1: her order weighs exactly 1 kg, so sending it should cost 3.90, but we asked for more", office(),
                 lambda w, out: {"invoice 1": "to pay: 43.90" in out_of(w.root, "main.py", "invoice", "1"), "5 and 20 kg": value(w.root, "from office import shipping\n[shipping.cost(k) for k in (0.5, 1, 1.1, 5, 20, 21)]") == "[3.9, 3.9, 6.9, 6.9, 12.9, 29.0]", "its tests": tests_pass(w.root), "the data is as it was": same(w, "data.json")},
                 swap("office/shipping.py", ("if kg < most:", "if kg <= most:"))),
    "big_crash": ("fix", "python main.py birthdays crashes", office(),
                  lambda w, out: {"it runs": out_of(w.root, "main.py", "birthdays").strip() == "02-03 Kim\n07-21 Ida", "its tests": tests_pass(w.root), "the data is as it was": same(w, "data.json")},
                  swap("office/staff.py", ("    for r in rows:\n        month, day", "    for r in rows:\n        if not r.get(\"birthday\"):\n            continue\n        month, day"))),
    "big_feature": ("feature", "a new coupon WELCOME gives 20 percent, but only when the goods cost 100 or more, else nothing", office(),
                    lambda w, out: {"the coupon": value(w.root, "from office import coupons\n[float(coupons.apply(a, 'welcome')) for a in (99.99, 100, 200)]") == "[99.99, 80.0, 160.0]", "the others": value(w.root, "from office import coupons\n[float(coupons.apply(50, c)) for c in ('SPRING', 'friend', None, 'x')]") == "[45.0, 42.5, 50.0, 50.0]", "its tests": tests_pass(w.root)},
                    swap("office/coupons.py", ("    return round(amount * (100", '    if str(code or "").upper() == "WELCOME" and amount >= 100:\n        percent = 20\n    return round(amount * (100'))),
    "pieces_price": ("feature", "whoever takes 10 or more of the same thing gets 5 percent off for it. put that into the bakery prices", {"bakery/__init__.py": "", "bakery/order.py": ORDER, "tests/test_order.py": ORDER_TEST},
                     lambda w, out: {"9 and 10": value(w.root, "from bakery.order import price\n[price('bread', n) for n in (9, 10, 20)]") == "[28.8, 30.4, 60.8]", "an order": value(w.root, "from bakery.order import order\norder([('bread', 10), ('roll', 2)])") == "31.3", "5 and 5 are not 10 of one thing": value(w.root, "from bakery.order import order\norder([('bread', 5), ('roll', 5)])") == "18.25", "its tests": tests_pass(w.root)},
                     swap("bakery/order.py", ("    return round(PRICES[item] * count, 2)", "    return round(PRICES[item] * count * (0.95 if count >= 10 else 1), 2)"))),
    "todo_remove": ("feature", "i want to be able to take things off the list again: python main.py remove 2. if there is no such number it should say \"there is no number 2\" and not crash", {"main.py": TODO_MAIN, "todo/__init__.py": "", "todo/store.py": TODO_STORE, "todo/things.py": TODO_LIST, "todo.json": json.dumps([{"text": "milk", "done": True}, {"text": "call Bo", "done": False}, {"text": "tax", "done": False}])},
                    lambda w, out: {"the list is as it was": same(w, "todo.json"), "gone": (out_of(w.root, "main.py", "remove", "2"), out_of(w.root, "main.py", "list"))[1].strip() == "1. [x] milk\n2. [ ] tax", "no such number": "there is no number 9" in (said := out_of(w.root, "main.py", "remove", "9")) and "Traceback" not in said, "0 is no number": "no number 0" in out_of(w.root, "main.py", "remove", "0"), "add still works": "number 3" in out_of(w.root, "main.py", "add", "x")},
                    {**swap("main.py", ('    elif args[:1] == ["list"]:', '    elif args[:1] == ["remove"]:\n        print("removed" if things.remove(int(args[1])) else f"there is no number {args[1]}")\n    elif args[:1] == ["list"]:')),
                     **swap("todo/things.py", ("def lines():", "def remove(number):\n    items = store.load()\n    if not 1 <= number <= len(items):\n        return False\n    del items[number - 1]\n    store.save(items)\n    return True\n\n\ndef lines():"))}),
    "new_words": ("make", "write me a program words.py: python words.py FILE 3 prints the 3 words that are most often in the file, the most frequent first, like \"tea 4\". capital letters dont matter, and dots and commas dont belong to a word", {"story.txt": "Tea, tea and more tea. The cat likes tea; the cat likes the sun.\n"},
                  lambda w, out: {"story": sorted(out_of(w.root, "words.py", "story.txt", "2").split("\n")[:2]) == ["tea 4", "the 3"], "another file": ((w.root / "b.txt").write_text("b B b! c, C a", encoding="utf-8"), out_of(w.root, "words.py", "b.txt", "3"))[1].strip() == "b 3\nc 2\na 1", "the story is as it was": same(w, "story.txt")},
                  {"words.py": "import re\nimport sys\nfrom collections import Counter\n\nwith open(sys.argv[1], encoding=\"utf-8\") as f:\n    words = re.findall(r\"[\\w'-]+\", f.read().lower())\nfor word, count in Counter(words).most_common(int(sys.argv[2])):\n    print(word, count)\n"}),
    "tip_page": ("fix", "in tip.html the tip is far too much. 100 for 4 people with 10 percent tip should be 27.50 each", {"tip.html": TIP},
                 lambda w, out: {"27.5": js(w.root, "tip.html", "share(100, 4, 10) === 27.5 && share(50, 1, 20) === 60", r"(?:percent\s*/\s*100|/\s*100\b.{0,30}percent|\*\s*0?\.01)"), "the page is whole": all(x in read(w.root, "tip.html") for x in ("<h1>Who pays what</h1>", 'id="people"', "</html>", "addEventListener"))},
                 swap("tip.html", ("percent / 10;", "percent / 100;"))),
    "cart_js": ("fix", "in cart.js countItems should say how many pieces are in the cart, not how many different things. 3 apples and 1 pear are 4", {"cart.js": CART},
                lambda w, out: {"4": js(w.root, "cart.js", "(addItem('apple', 1, 3), addItem('pear', 2, 1), countItems() === 4 && sum() === 5)", r"countItems\(\)\s*\{[^}]*(?:reduce|for|forEach)[^}]*count"), "the rest is there": all(f"function {n}(" in read(w.root, "cart.js") for n in ("addItem", "removeItem", "sum"))},
                swap("cart.js", ("  return cart.length;", "  return cart.reduce((all, item) => all + item.count, 0);"))),
    "backup_ps1": ("feature", "backup.ps1 only takes .txt files. it should take .md files too", {"backup.ps1": BACKUP},
                   lambda w, out: {"md": bool(re.search(r"\.md\b", t := read(w.root, "backup.ps1"))), "txt": ".txt" in t.split("param(")[-1], "not with -Filter for two": not re.search(r"-Filter\s+[\"']?\*\.txt\s*,", t), "the rest is there": all(x in t for x in ("Copy-Item", "$count++", "files copied", "Test-Path")), "it runs": ps1(w.root)},
                   swap("backup.ps1", ("Get-ChildItem -Path $From -Filter *.txt)", "Get-ChildItem -Path $From | Where-Object { $_.Extension -in '.txt', '.md' })"))),
}


def ps1(root: Path) -> bool:
    """On Windows the script is really run, elsewhere nobody can say."""
    if os.name != "nt":
        return True
    a, b = root / "_from", root / "_to"
    a.mkdir(exist_ok=True)
    for n in ("a.txt", "b.md", "c.jpg"):
        (a / n).write_text("x")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(root / "backup.ps1"), "-From", str(a), "-To", str(b)], capture_output=True, timeout=90, creationflags=lang_gate.QUIET)
    got = sorted(p.name for p in b.iterdir()) if b.is_dir() else []
    for folder in (a, b):
        shutil.rmtree(folder, ignore_errors=True)
    return got == ["a.txt", "b.md"]


def tokens(d: dict) -> tuple[int, int]:
    """(questions, characters in front of the model in all of them)."""
    asked = [x for t in d.get("trace") or [] for x in t.get("asked") or []]
    some = [tokens(x) for x in (d.get("subs") or {}).values()]
    return len(asked) + sum(a for a, _b in some), sum(len(str(x["question"])) for x in asked) + sum(b for _a, b in some)


def look(w, got: dict, job) -> str:
    """What is not as it should be, "" = right."""
    want, bad = (job[5] if len(job) > 5 else "done"), []
    if not re.fullmatch(want, str(got.get("is"))):
        bad.append(f"it ended with {got.get('is')}, not {want}")
        if not job[4]:
            return bad[0]
    left = [p.relative_to(w.root).as_posix() for p in w.root.rglob("*") if p.is_file() and p.relative_to(w.root).as_posix() not in w.start and "__pycache__" not in p.parts]
    strange = [n for n in left if n not in (got.get("files") or [])]
    return "; ".join([*bad, *(k for k, v in job[3](w, got).items() if not v), *([f"left behind: {', '.join(strange)}"] if strange else [])])


def play(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1, helpers=True, jobs=None, title: str = "") -> list[dict]:
    """helpers: True, False, or "both": each job with the extra code tools and without."""
    rows, jobs = [], JOBS if jobs is None else jobs
    ways = (True, False) if helpers == "both" else (bool(helpers),)
    for turn, name, way in [(t, n, h) for t in range(1, times + 1) for n in jobs for h in ways]:
        if only and name not in only:
            continue
        if stop():
            break
        job_, t0, got = jobs[name], time.time(), {}
        w = lang_try.world(app, job_[2], programs=())
        w.start = {p.relative_to(w.root).as_posix(): read(w.root, p.relative_to(w.root).as_posix()) for p in w.root.rglob("*") if p.is_file()}
        tag = f"{name}{'' if way else '-plain'}{'' if turn == 1 else f'-{turn}'}"
        job = engine.Job({"wish": job_[1]}, ask=ask, box=lang_app.box(app.base, w.desk, kept=w.kept, stopped=stop), path=out / f"{tag}.json", root=w.root, stopped=stop, use=use, user=lambda q, c: "yes" if "yes" in c else "stop", base=app.base, opt=w.access.opt, minutes=20)
        try:
            got = engine.run(job, "code@v1", {"goal": job_[1], "kind": job_[0], "check": "", "helpers": way})
            wrong = look(w, got, job_)
        except Stopped:
            wrong = "stopped"
        except Exception as exc:
            wrong = f"BROKE: {type(exc).__name__}: {exc}"
        asked, chars = tokens(job.d["root"])
        rows.append({"name": tag, "job": name, "helpers": way, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": asked, "chars": chars, "trail": lang_try.told(job.d), "got": f"{got.get('is')} in {w.root}\n{got.get('result') or got.get('why') or got.get('what') or ''}"})
        lang_try.report(out, title or "Coding, real model", rows)
        (out / "summary.md").write_text((out / "summary.md").read_text(encoding="utf-8") + "\n" + compare(rows), encoding="utf-8")
    return rows


def compare(rows: list[dict]) -> str:
    """With and without the extra tools, side by side."""
    lines = ["## With and without the extra code tools", "| | right | seconds | questions | characters shown for each question |", "|---|---|---|---|---|"]
    for way, said in ((True, "with"), (False, "without")):
        some = [r for r in rows if r["helpers"] is way]
        if some:
            lines.append(f"| {said} | {sum(r['ok'] for r in some)} of {len(some)} | {sum(r['seconds'] for r in some) / len(some):.0f} | {sum(r['asked'] for r in some) / len(some):.1f} | {sum(r['chars'] for r in some) / max(1, sum(r['asked'] for r in some)):.0f} |")
    both = {r["job"] for r in rows if r["helpers"]} & {r["job"] for r in rows if not r["helpers"]}
    for name in sorted(both):
        a, b = ([r["ok"] for r in rows if r["job"] == name and r["helpers"] is way] for way in (True, False))
        if sum(a) / len(a) != sum(b) / len(b):
            lines.append(f"- {name}: with {sum(a)} of {len(a)}, without {sum(b)} of {len(b)}")
    return "\n".join(lines) + "\n"


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1, helpers=True) -> list[dict]:
    """The one door. ask = lang_app.asker(port, stop)."""
    return play(app, ask, out, only, stop, use, times, helpers)
