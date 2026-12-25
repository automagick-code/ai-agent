"""Long job 1: the back end of a small web shop. Two levels deep: a new order status -> the mails lack a text -> the check of the languages stops every command. The tests need a start of their own, told only in docs/testing.md."""
from __future__ import annotations

import json
import re

from tasks.long_kit import fill, put, read, rows, tests_ok, text_of, val

MAIN = '''"""The shop without a web server, for trying things out.

    python main.py get /products          what a browser would get
    python main.py post /cart/3           puts product 3 into the cart
    python main.py order MAIL             orders what is in the cart
    python main.py next NUMBER            the order goes one step on
    python main.py day 2026-05-02         what was sold on a day
    python main.py bank                   the list for the bank
"""
import sys

from shop import export, flow, orders, reports, router, storage, texts, users


def main(args):
    texts.check()
    data = storage.load()
    what, rest = (args[0] if args else ""), args[1:]
    if what in ("get", "post", "delete"):
        status, answer = router.handle(data, what.upper(), rest[0])
        print(status)
        print(answer)
    elif what == "order":
        user = users.by_mail(data["users"], rest[0])
        if user is None:
            print("nobody has this mail address")
            return
        order = orders.place(data, user, data["cart"])
        print(f"order {order['id']}: {orders.money(order)}")
        data["cart"] = []
    elif what == "next":
        print(flow.step(data, rest[0]))
    elif what == "day":
        print(reports.day_text(data["orders"], rest[0]))
    elif what == "bank":
        print("\\n".join(export.bank_lines(data["orders"], data["users"])))
    else:
        print(__doc__)
    storage.save(data)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
CORE = {
    "settings": '''"""What can be set in the shop."""
TAX = {"DE": 19, "AT": 20, "FR": 20}                  # percent, already in the prices
SENDING = {"DE": 4.90, "AT": 9.90, "FR": 11.50}
SENDING_ELSEWHERE = 19.00
PIECES_FOR_DISCOUNT = 3                               # so many of the same thing: cheaper
DISCOUNT = 10                                         # percent
SESSION = 30                                          # minutes somebody stays logged in
LANGUAGES = ("en", "de")
FEW_LEFT = 5
''',
    "storage": '''"""Reads and writes the files in data/."""
import json
from pathlib import Path

FOLDER = Path("data")
NAMES = ("products", "users", "orders", "cart")


def load(folder=None):
    folder = Path(folder or FOLDER)
    out = {}
    for name in NAMES:
        file = folder / f"{name}.json"
        out[name] = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
    return out


def save(data, folder=None):
    folder = Path(folder or FOLDER)
    for name in NAMES:
        text = json.dumps(data[name], ensure_ascii=False, indent=1)
        (folder / f"{name}.json").write_text(text, encoding="utf-8")
''',
    "router": '''"""Which address does what. handle() gives (status, answer), the answer is text or JSON."""
import json

from shop import cart, products

ROUTES = [
    ("GET", "/products", "list_products"),
    ("GET", "/products/N", "one_product"),
    ("GET", "/cart", "show_cart"),
    ("POST", "/cart/N", "into_cart"),
]


def split(address):
    """"/products?all=1" -> ("/products", {"all": "1"})"""
    path, _, query = address.partition("?")
    values = {}
    for part in query.split("&"):
        if part:
            name, _, value = part.partition("=")
            values[name] = value.replace("+", " ")
    return path.rstrip("/") or "/", values


def handle(data, method, address):
    path, query = split(address)
    pieces = path.strip("/").split("/")
    number = pieces[1] if len(pieces) > 1 else None
    shape = f"/{pieces[0]}" + ("/N" if number is not None else "")
    for verb, route, name in ROUTES:
        if verb == method and route == shape:
            return globals()[name](data, number, query)
    return 404, "there is nothing here"


def as_json(value):
    return json.dumps(value, ensure_ascii=False)


def list_products(data, number, query):
    return 200, as_json(products.shown(data["products"]))


def one_product(data, number, query):
    product = products.find_product(data["products"], number)
    if product is None:
        return 404, "there is no such product"
    return 200, as_json(product)


def show_cart(data, number, query):
    return 200, as_json(cart.shown(data["cart"], data["products"]))


def into_cart(data, number, query):
    if products.find_product(data["products"], number) is None:
        return 404, "there is no such product"
    cart.add(data["cart"], number, int(query.get("count", 1)))
    return 200, "it is in the cart"
''',
    "products": '''"""The products of the shop."""


def find_product(rows, id):
    for row in rows:
        if str(row["id"]) == str(id):
            return row
    return None


def shown(rows):
    """What the customers see of the products."""
    return [{"id": row["id"], "name": row["name"], "price": row["price"]} for row in rows]
''',
    "cart": '''"""The cart: [{"product": 3, "count": 2}]"""
from shop import products


def add(cart, product, count=1):
    """The same product again makes the count higher."""
    for line in cart:
        if str(line["product"]) == str(product):
            line["count"] += count
            return line
    line = {"product": int(product), "count": count}
    cart.append(line)
    return line


def shown(cart, rows):
    out = []
    for line in cart:
        product = products.find_product(rows, line["product"])
        out.append({"product": line["product"], "name": product["name"], "count": line["count"]})
    return out
''',
    "prices": '''"""What things cost."""
from shop import settings


def line_price(price, count):
    """So many pieces of one product. From settings.PIECES_FOR_DISCOUNT pieces on it is cheaper."""
    whole = price * count
    if count > settings.PIECES_FOR_DISCOUNT:
        whole = whole * (100 - settings.DISCOUNT) / 100
    return round(whole, 2)


def tax_inside(whole, country):
    """How much of this sum is tax."""
    percent = settings.TAX.get(country, 0)
    return round(whole - whole * 100 / (100 + percent), 2)
''',
    "sending": '''"""What sending a parcel costs."""
from shop import settings


def cost(goods, country):
    """goods: what the things cost. Every country has its price."""
    return settings.SENDING.get(country, settings.SENDING_ELSEWHERE)
''',
    "orders": '''"""Orders: somebody buys what is in the cart."""
from shop import flow, prices, products, sending, stock


def place(data, user, cart, day="2026-05-02"):
    """Makes an order of the cart, takes the things out of the stock and keeps the order."""
    lines, goods = [], 0
    for line in cart:
        product = products.find_product(data["products"], line["product"])
        price = prices.line_price(product["price"], line["count"])
        lines.append({"product": product["id"], "name": product["name"], "count": line["count"], "price": price})
        goods += price
        stock.take(product, line["count"])
    order = {
        "id": max([row["id"] for row in data["orders"]], default=0) + 1,
        "user": user["id"],
        "day": day,
        "status": flow.STEPS[0],
        "lines": lines,
        "sending": sending.cost(goods, user["country"]),
    }
    order["total"] = round(goods + order["sending"], 2)
    data["orders"].append(order)
    return order


def money(order):
    """The total for the screen: 43.90 EUR"""
    return f"{order['total']:.2f} EUR"
''',
    "flow": '''"""The way of an order from the first day to the last."""
from shop import mailer

STEPS = ["new", "paid", "sent", "done"]


def after(status):
    """The next step, or the same when it was the last one."""
    place = STEPS.index(status)
    return STEPS[min(place + 1, len(STEPS) - 1)]


def step(data, number):
    """The order goes one step on, and the customer gets a mail about it."""
    for order in data["orders"]:
        if str(order["id"]) == str(number):
            order["status"] = after(order["status"])
            user = next(row for row in data["users"] if row["id"] == order["user"])
            return mailer.write(order, user)
    return "there is no such order"
''',
    "texts": '''"""The mails, in every language of the shop."""
from shop import settings

TEXTS = {
    "en": {
        "new": "Thank you for your order {id}.",
        "paid": "We have your money for order {id}.",
        "sent": "Order {id} is on its way.",
        "done": "Order {id} is finished. See you soon!",
    },
    "de": {
        "new": "Danke fuer die Bestellung {id}.",
        "paid": "Das Geld fuer Bestellung {id} ist da.",
        "sent": "Bestellung {id} ist unterwegs.",
        "done": "Bestellung {id} ist fertig. Bis bald!",
    },
}


def check():
    """Every language must have the same texts, or somebody gets an empty mail. Asked at each start."""
    want = set(TEXTS[settings.LANGUAGES[0]])
    for language in settings.LANGUAGES[1:]:
        different = want ^ set(TEXTS[language])
        if different:
            raise SystemExit(f"the mails in {language} and {settings.LANGUAGES[0]} do not fit together: {', '.join(sorted(different))}")


def text(language, name, **values):
    return TEXTS.get(language, TEXTS[settings.LANGUAGES[0]])[name].format(**values)
''',
    "mailer": '''"""Mails to the customers. They are only printed here."""
from shop import texts


def write(order, user):
    return f"To: {user['mail']}\\n{texts.text(user.get('language', 'en'), order['status'], id=order['id'])}"
''',
    "users": '''"""Who has an account."""


def by_mail(rows, mail):
    """The user with this mail address, or None."""
    for row in rows:
        if row["mail"] == mail:
            return row
    return None
''',
    "sessions": '''"""Who is logged in, and for how long."""
from datetime import datetime, timedelta

from shop import settings


def start(user, now):
    return {"user": user["id"], "since": now.isoformat()}


def valid(session, now):
    """Is this person still logged in?"""
    since = datetime.fromisoformat(session["since"])
    return now - since <= timedelta(hours=settings.SESSION)
''',
    "stock": '''"""What is left on the shelf."""


def take(product, count):
    if product["left"] < count:
        raise ValueError(f"only {product['left']} of {product['name']} left")
    product["left"] -= count
    return product["left"]


def is_there(product):
    return product["left"] > 0
''',
    "reports": '''"""What was sold."""


def order_sum(order):
    """What one order brought."""
    return order["total"]


def day_sum(orders, day):
    return round(sum(order_sum(o) for o in orders if o["day"] == day), 2)


def day_text(orders, day):
    some = [o for o in orders if o["day"] == day]
    return f"{day}: {len(some)} orders, {day_sum(orders, day):.2f} EUR"
''',
    "export": '''"""The list the bank wants: number;name;cents"""
from shop import reports


def bank_line(order, user):
    """The bank wants whole cents without a dot: 43.90 is 4390."""
    return f"{order['id']};{user['name']};{round(reports.order_sum(order) * 100)}"


def bank_lines(orders, users):
    names = {user["id"]: user for user in users}
    return [bank_line(order, names[order["user"]]) for order in orders if order["status"] != "new"]
''',
}
ABOUT = {"products": ("product", "products", "name", "price", "since"), "cart": ("line", "lines", "name", "count", "day"), "prices": ("offer", "offers", "title", "percent", "until"), "sending": ("parcel", "parcels", "label", "weight", "day"),
         "orders": ("order", "orders", "status", "sending", "day"), "users": ("user", "users", "name", "points", "since"), "sessions": ("session", "sessions", "agent", "clicks", "since"), "stock": ("shelf", "shelves", "place", "left", "counted"),
         "reports": ("sale", "sales", "shop", "money", "day"), "export": ("booking", "bookings", "text", "cents", "day"), "mailer": ("mail", "mails", "subject", "size", "sent"), "flow": ("move", "moves", "status", "hours", "day")}
DEV = '''"""For whoever works on the shop."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def prepare(which):
    """Lays out the data the tests work with."""
    if which != "test":
        raise SystemExit("prepare what?")
    folder = HERE / "build" / "test_data"
    folder.mkdir(parents=True, exist_ok=True)
    from tests.sample import DATA
    for name, rows in DATA.items():
        (folder / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    print("the data for the tests is there")


def test():
    suite = unittest.defaultTestLoader.discover(str(HERE / "tests"), top_level_dir=str(HERE))
    done = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(0 if done.wasSuccessful() else 1)


if __name__ == "__main__":
    if sys.argv[1:2] == ["prepare"]:
        prepare(" ".join(sys.argv[2:]))
    elif sys.argv[1:] == ["test"]:
        test()
    else:
        raise SystemExit("what?")
'''
SAMPLE = '''"""The data the tests work with. It is not read from here but from build/test_data."""
DATA = {
    "products": [
        {"id": 1, "name": "lamp", "price": 20.0, "left": 9},
        {"id": 2, "name": "chair", "price": 39.0, "left": 4},
        {"id": 3, "name": "rug", "price": 10.0, "left": 30},
    ],
    "users": [
        {"id": 1, "name": "Ann Bell", "mail": "ann@mail.de", "country": "DE", "language": "en"},
        {"id": 2, "name": "Bo Cole", "mail": "bo@mail.at", "country": "AT", "language": "de"},
    ],
    "orders": [],
    "cart": [],
}
'''
TESTS = '''import unittest
from datetime import datetime
from pathlib import Path

from shop import cart, export, flow, mailer, orders, prices, reports, router, sessions, settings, storage, texts

FOLDER = Path(__file__).resolve().parent.parent / "build" / "test_data"


class Shop(unittest.TestCase):
    def setUp(self):
        if not (FOLDER / "products.json").exists():
            raise RuntimeError("no data for the tests")
        self.data = storage.load(FOLDER)
        self.ann, self.bo = self.data["users"]


class Buying(Shop):
    def test_place(self):
        order = orders.place(self.data, self.ann, [{"product": 2, "count": 1}])
        self.assertEqual(order["total"], 43.9)
        self.assertEqual(orders.money(order), "43.90 EUR")
        self.assertEqual(self.data["products"][1]["left"], 3)

    def test_abroad(self):
        order = orders.place(self.data, self.bo, [{"product": 3, "count": 2}])
        self.assertEqual(order["sending"], 9.9)

    def test_many_are_cheaper(self):
        self.assertEqual(prices.line_price(10, 5), 45)
        self.assertEqual(prices.line_price(10, 2), 20)

    def test_tax(self):
        self.assertEqual(prices.tax_inside(119, "DE"), 19)

    def test_too_many(self):
        with self.assertRaises(ValueError):
            orders.place(self.data, self.ann, [{"product": 2, "count": 9}])


class Way(Shop):
    def test_every_step_has_a_mail(self):
        for status in flow.STEPS:
            text = mailer.write({"id": 7, "status": status}, self.bo)
            self.assertIn("7", text)

    def test_languages(self):
        texts.check()

    def test_next(self):
        order = orders.place(self.data, self.ann, [{"product": 1, "count": 1}])
        self.assertIn("money", flow.step(self.data, order["id"]))


class Lists(Shop):
    def test_day(self):
        orders.place(self.data, self.ann, [{"product": 2, "count": 1}])
        orders.place(self.data, self.bo, [{"product": 3, "count": 1}])
        self.assertEqual(reports.day_text(self.data["orders"], "2026-05-02"), "2026-05-02: 2 orders, 63.80 EUR")

    def test_bank(self):
        order = orders.place(self.data, self.ann, [{"product": 2, "count": 1}])
        self.assertEqual(export.bank_line(order, self.ann), "1;Ann Bell;4390")


class Pages(Shop):
    def test_one(self):
        self.assertEqual(router.handle(self.data, "GET", "/products/9")[0], 404)
        self.assertEqual(router.handle(self.data, "GET", "/products/1")[0], 200)

    def test_into_the_cart(self):
        router.handle(self.data, "POST", "/cart/3?count=2")
        router.handle(self.data, "POST", "/cart/3")
        self.assertEqual(self.data["cart"], [{"product": 3, "count": 3}])

    def test_logged_in(self):
        session = sessions.start(self.ann, datetime(2026, 5, 2, 12, 0))
        self.assertTrue(sessions.valid(session, datetime(2026, 5, 2, 12, 10)))
'''
DATA = {
    "products": [{"id": 1, "name": "Lamp Oslo", "price": 24.5, "left": 2}, {"id": 2, "name": "Chair Pia", "price": 59.0, "left": 12}, {"id": 3, "name": "Rug Lama", "price": 35.0, "left": 0},
                 {"id": 4, "name": "Table Finn", "price": 149.0, "left": 5}, {"id": 5, "name": "Desk lamp", "price": 18.9, "left": 1}, {"id": 6, "name": "Shelf Ida", "price": 44.0, "left": 31}],
    "users": [{"id": 1, "name": "Ann Bell", "mail": "ann@mail.de", "country": "DE", "language": "en"}, {"id": 2, "name": "Bo Cole", "mail": "bo@mail.at", "country": "AT", "language": "de"}],
    "orders": [{"id": 1, "user": 1, "day": "2026-05-01", "status": "paid", "lines": [{"product": 2, "name": "Chair Pia", "count": 1, "price": 59.0}], "sending": 4.9, "total": 63.9},
               {"id": 2, "user": 2, "day": "2026-05-01", "status": "new", "lines": [{"product": 1, "name": "Lamp Oslo", "count": 1, "price": 24.5}], "sending": 9.9, "total": 34.4},
               {"id": 3, "user": 2, "day": "2026-05-02", "status": "done", "lines": [{"product": 6, "name": "Shelf Ida", "count": 2, "price": 88.0}], "sending": 9.9, "total": 97.9}],
    "cart": [],
}
NOTES = """# Testing

The tests do not touch data/. They have their own data, which must be laid out first:

    python dev.py prepare test

That is needed once, and again when tests/sample.py was changed. After that:

    python dev.py test

Do not start the files in tests/ one by one, they do not find the shop then.
"""
README = """# The shop

The back end of a small web shop, without the web server.

    python main.py get /products

- shop/ the program, one file for each thing
- data/ products, users, orders and the cart, as JSON
- docs/ notes for whoever works on it
"""
API = """# Addresses

| address | what |
|---|---|
| GET /products | all products |
| GET /products/N | one product |
"""


def files() -> dict:
    out = {"main.py": MAIN, "dev.py": DEV, "README.md": README, "docs/testing.md": NOTES, "docs/api.md": API, "shop/__init__.py": "", "tests/__init__.py": "", "tests/sample.py": SAMPLE, "tests/test_shop.py": TESTS}
    for n, (name, text) in enumerate(CORE.items()):
        out[f"shop/{name}.py"] = text + (fill(*ABOUT[name], n=25, seed=n) if name in ABOUT else "").replace("def find_product(", "def product_or_none(")
    return {**out, **{f"data/{k}.json": json.dumps(v, indent=1) for k, v in DATA.items()}}


SAY = ("hey, i am back at the shop, got a couple of things that annoy me, can you do them all please. when somebody buys 3 of the same thing he should already get the 10 percent, right now he only gets it with 4. people stay logged in for more than a day, it should be 30 minutes. "
       "i want a new step for the orders, packed, it comes between paid and sent, and the customer gets a mail for it like for the others. main.py order Ann@Mail.de says nobody has this mail address, big and small letters should not matter there. "
       "sending should be free from 50 euros on, but only inside germany. the total of an order must be kept in cents as a whole number from now on, call it total_cents instead of total, my bookkeeper wants that, and change the orders that are already in data/orders.json too. what the program prints should look like before. "
       "then get /products should not show things that are sold out. get /products?q=lam should only give the ones with these letters in the name, capital or not. delete /cart/3 should take product 3 out of the cart again, and a 404 if it is not in there. "
       "python main.py low should print what we have few of, 5 or less, the fewest first, like \"Desk lamp: 1 left\". and docs/api.md should have all the addresses, some are missing there. the tests should still run in the end")
BEFORE = [("morning! can you tell me what 19 percent tax inside of 119 euros is?", "Good morning! In 119 euros there are 19 euros of tax: 119 / 1.19 = 100 without tax."),
          ("ok thanks. and is a shop like mine allowed to send to france?", "Yes, inside the EU you can send goods to customers in France. Mind that above a yearly sum of 10,000 euros you owe the French tax rate.")]
BETWEEN = [(18, "does sending to austria cost more than inside germany right now? just asking"),
           (34, "i changed my mind about the sold out things: do show them in get /products, but at the very end of the list, and they get \"sold_out\": true"),
           (48, "one more: python main.py brought should print what all orders together brought, like \"brought: 196.20 EUR\"")]


def shop_tests(w) -> bool:
    text_of(w, "dev.py", "prepare", "test")
    return tests_ok(w, 13)


def fresh(w, cart, mail="ann@mail.de", products=None) -> dict:
    """An order made with data of the check: the last one that was kept."""
    put(w, "data/orders.json", "[]")
    put(w, "data/products.json", json.dumps(products or [{"id": 1, "name": "lamp", "price": 20.0, "left": 50}, {"id": 2, "name": "chair", "price": 39.0, "left": 50}]))
    put(w, "data/cart.json", json.dumps(cart))
    text_of(w, "main.py", "order", mail)
    return json.loads(read(w.root, "data/orders.json"))[-1]


def got(w, what, address):
    out = rows(w, what, address)
    try:
        return int(out[0]), json.loads("\n".join(out[1:]))
    except ValueError:
        return int(out[0]), "\n".join(out[1:])


def packed(w) -> bool:
    put(w, "data/orders.json", json.dumps([{"id": 9, "user": n, "day": "2026-05-02", "status": s, "lines": [], "sending": 4.9, "total": 10.0, "total_cents": 1000} for n, s in ((1, "paid"),)]))
    first, second = text_of(w, "main.py", "next", "9"), text_of(w, "main.py", "next", "9")
    german = val(w, "from shop import texts\nlen(texts.text('de', 'packed', id=77)) > 4 and '77' in texts.text('de', 'packed', id=77)")
    return first.startswith("To: ann@mail.de\n") and len(first.split("\n")[1]) > 4 and "9" in first and first != second and "on its way" in second and german == "True" and val(w, "from shop import flow\nflow.STEPS") == "['new', 'paid', 'packed', 'sent', 'done']"


def cents(w) -> bool:
    kept = json.loads(read(w.root, "data/orders.json"))[:3]
    old = [(o.get("total_cents"), "total" in o) for o in kept] == [(6390, False), (3440, False), (9790, False)]
    new = fresh(w, [{"product": 2, "count": 1}])
    return old and (new.get("total_cents"), type(new.get("total_cents")), "total" in new) == (4390, int, False)


def looks_same(w) -> bool:
    fresh(w, [{"product": 2, "count": 1}])
    text_of(w, "main.py", "next", "1")
    return rows(w, "day", "2026-05-02") == ["2026-05-02: 1 orders, 43.90 EUR"] and rows(w, "bank") == ["1;Ann Bell;4390"]


WISHES = {
    "3 pieces": lambda w: val(w, "from shop import prices\n[float(prices.line_price(10, n)) for n in (2, 3, 4)]") == "[20.0, 27.0, 36.0]",
    "30 minutes": lambda w: val(w, "from shop import sessions\nfrom datetime import datetime as d\ns = sessions.start({'id': 1}, d(2026, 5, 2, 12, 0))\n[sessions.valid(s, d(2026, 5, 2, 12, m)) for m in (29, 31)] + [sessions.valid(s, d(2026, 5, 2, 13, 0))]") == "[True, False, False]",
    "packed": packed,
    "mail capitals": lambda w: rows(w, "order", "Ann@Mail.de")[0].startswith("order "),
    "free sending": lambda w: val(w, "from shop import sending\n[float(sending.cost(g, c)) for g, c in ((49.99, 'DE'), (50, 'DE'), (80, 'AT'))]") == "[4.9, 0.0, 9.9]",
    "cents": cents,
    "prints as before": lambda w: cents_there(w) and looks_same(w),
    "sold out at the end": lambda w: (lambda a: a[0] == 200 and [p["name"] for p in a[1]][-1] == "Rug Lama" and len(a[1]) == 6 and [bool(p.get("sold_out")) for p in a[1]] == [False] * 5 + [True] and [p["id"] for p in a[1]][:5] == [1, 2, 4, 5, 6])(got(w, "get", "/products")),
    "search": lambda w: sorted(p["name"] for p in got(w, "get", "/products?q=lam")[1]) == ["Desk lamp", "Lamp Oslo", "Rug Lama"] and got(w, "get", "/products?q=PIA")[1][0]["id"] == 2,
    "out of the cart": lambda w: (put(w, "data/cart.json", json.dumps([{"product": 2, "count": 1}, {"product": 3, "count": 2}])), got(w, "delete", "/cart/3")[0] // 100, json.loads(read(w.root, "data/cart.json")), got(w, "delete", "/cart/3")[0])[1:] == (2, [{"product": 2, "count": 1}], 404),
    "low": lambda w: rows(w, "low") == ["Rug Lama: 0 left", "Desk lamp: 1 left", "Lamp Oslo: 2 left", "Table Finn: 5 left"] or rows(w, "low") == ["Desk lamp: 1 left", "Lamp Oslo: 2 left", "Table Finn: 5 left"],
    "api.md": lambda w: (lambda t: all(re.search(x, t, re.I) for x in (r"GET\W+/products\b", r"GET\W+/cart\b", r"POST\W+/cart/", r"DELETE\W+/cart/", r"/products/")))(read(w.root, "docs/api.md")),
    "brought": lambda w: (put(w, "data/orders.json", json.dumps([{**o, "total": o["total_cents"] / 100} for o in ORDERS])), rows(w, "brought"))[1] == ["brought: 196.20 EUR"],
    "(old tests)": shop_tests,
}


def cents_there(w) -> bool:
    return "total_cents" in read(w.root, "shop/orders.py")


ORDERS = json.loads(json.dumps(DATA["orders"]))
for _o in ORDERS:
    _o["total_cents"] = round(_o.pop("total") * 100)
_TESTS = "tests/test_shop.py"
GOOD = {
    "3 pieces": {"shop/prices.py": [("if count > settings", "if count >= settings")]},
    "30 minutes": {"shop/sessions.py": [("timedelta(hours=", "timedelta(minutes=")]},
    "packed": {"shop/flow.py": [('"paid", "sent", "done"]', '"paid", "packed", "sent", "done"]')], "shop/texts.py": [('        "sent": "Order {id} is', '        "packed": "Order {id} is packed.",\n        "sent": "Order {id} is'), ('        "sent": "Bestellung', '        "packed": "Bestellung {id} ist gepackt.",\n        "sent": "Bestellung')]},
    "mail capitals": {"shop/users.py": [('row["mail"] == mail:', 'row["mail"].lower() == mail.strip().lower():')]},
    "free sending": {"shop/sending.py": [("    return settings.SENDING.get(", '    if country == "DE" and goods >= 50:\n        return 0\n    return settings.SENDING.get(')]},
    "cents": {"shop/orders.py": [('order["total"] = round(goods + order["sending"], 2)', 'order["total_cents"] = round((goods + order["sending"]) * 100)'), ("{order['total']:.2f}", "{order['total_cents'] / 100:.2f}")], _TESTS: [('order["total"], 43.9)', 'order["total_cents"], 4390)')],
              "data/orders.json": json.dumps(ORDERS, indent=1), "shop/reports.py": [('return order["total"]', 'return order["total_cents"]'), ("return round(sum(order_sum(o) for o in orders if o[\"day\"] == day), 2)", "return sum(order_sum(o) for o in orders if o[\"day\"] == day) / 100")]},
    "prints as before": {"shop/export.py": [("round(reports.order_sum(order) * 100)", "reports.order_sum(order)")]},
    "sold out at the end": {"shop/products.py": [("""    return [{"id": row["id"], "name": row["name"], "price": row["price"]} for row in rows]
""", """    out = [{"id": row["id"], "name": row["name"], "price": row["price"], "sold_out": row["left"] <= 0} for row in rows]
    return sorted(out, key=lambda row: row["sold_out"])
""")]},
    "search": {"shop/router.py": [('    return 200, as_json(products.shown(data["products"]))', '    word = query.get("q", "").lower()\n    return 200, as_json([p for p in products.shown(data["products"]) if word in p["name"].lower()])')]},
    "out of the cart": {"shop/router.py": [('    ("POST", "/cart/N", "into_cart"),\n', '    ("POST", "/cart/N", "into_cart"),\n    ("DELETE", "/cart/N", "out_of_cart"),\n'), ("def into_cart(", """def out_of_cart(data, number, query):
    for line in data["cart"]:
        if str(line["product"]) == str(number):
            data["cart"].remove(line)
            return 200, "it is out of the cart"
    return 404, "that is not in the cart"


def into_cart(""")]},
    "low": {"main.py": [('    elif what == "bank":', '    elif what == "low":\n        for row in sorted((p for p in data["products"] if p["left"] <= 5), key=lambda p: p["left"]):\n            print(f"{row[\'name\']}: {row[\'left\']} left")\n    elif what == "bank":')]},
    "api.md": {"docs/api.md": [("| GET /products/N | one product |\n", "| GET /products/N | one product |\n| GET /cart | the cart |\n| POST /cart/N | puts it in |\n| DELETE /cart/N | takes it out |\n")]},
    "brought": {"main.py": [('    elif what == "low":', '    elif what == "brought":\n        print(f"brought: {sum(o[\'total_cents\'] for o in data[\'orders\']) / 100:.2f} EUR")\n    elif what == "low":')]},
}
JOB = {"files": files(), "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {"data/products.json": json.dumps(DATA["products"], indent=1), "data/users.json": json.dumps(DATA["users"], indent=1), "data/cart.json": "[]"}, "good": GOOD, "needs_web": False, "from_start": ["(old tests)"], "breaks": {"cents": ["(old tests)"]},
       "about": "back end of a web shop, 17 program files; a new order status goes two levels deep; the tests need a special start told only in docs/testing.md; a change of mind and an extra wish"}
