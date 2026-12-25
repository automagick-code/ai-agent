"""The files of the small office program (the job in tasks/long_office.py): ten modules, main.py, tests, data."""
from __future__ import annotations

import json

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


OFFICE = office()
LETTERS = '''"""Letters to customers."""
from office import customers


def greeting(customer):
    """How a letter begins: with the first name."""
    return "Dear " + customers.full_name(customer).split(" ")[0] + ","


def envelope(customer):
    """What stands on the envelope: B. Cole"""
    first, last = customers.full_name(customer).split(" ", 1)
    return f"{first[0]}. {last}"
'''
NAMES_TEST = '''

ANN = {"id": 1, "first": "Ann", "last": "Bell"}


class Letters(unittest.TestCase):
    def test_greeting(self):
        from office import letters
        self.assertEqual(letters.greeting(ANN), "Dear Ann,")

    def test_envelope(self):
        from office import letters
        self.assertEqual(letters.envelope(ANN), "A. Bell")
'''
FILES = {**OFFICE, "office/letters.py": LETTERS, "tests/test_office.py": OFFICE["tests/test_office.py"] + NAMES_TEST}
