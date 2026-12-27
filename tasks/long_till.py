"""Long job 9: a port. A 600-line program that came out of a decompiler (no names, numbers for everything) is written anew in another structure and must behave the same.
The old one is made here out of a clean one: names go, the modules become one file, the fields of the records become numbers. So the right answer is known, and small brothers of any size can be made."""
from __future__ import annotations

import ast
import contextlib
import dis
import io
import re

from tasks.long_kit import put, read
from tasks.playroom import out_of

CLEAN = {
    "parse": '''"""Reads the file with the commands of the day."""


def pieces(line):
    """Words of a line; what stands in quotes stays together."""
    out = []
    word = ""
    quoted = False
    begun = False
    for letter in line:
        if letter == '"':
            quoted = not quoted
            begun = True
        elif letter == " " and not quoted:
            if begun:
                out.append(word)
            word = ""
            begun = False
        else:
            word += letter
            begun = True
    if quoted:
        return None
    if begun:
        out.append(word)
    return out


def cents(text):
    """12.5 -> 1250, None when it is no money"""
    sign = 1
    if text.startswith("-"):
        sign = -1
        text = text[1:]
    whole, dot, rest = text.partition(".")
    if not whole.isdigit():
        return None
    if dot:
        if not rest.isdigit() or len(rest) > 2:
            return None
        if len(rest) == 1:
            rest += "0"
    else:
        rest = "00"
    return sign * (int(whole) * 100 + int(rest))


def count(text):
    if not text.isdigit():
        return None
    number = int(text)
    if number < 1 or number > 999:
        return None
    return number


def clock(text):
    """9:30 -> minutes since midnight"""
    hours, colon, minutes = text.partition(":")
    if not colon or not hours.isdigit() or not minutes.isdigit():
        return None
    if int(hours) > 23 or int(minutes) > 59 or len(minutes) != 2:
        return None
    return int(hours) * 60 + int(minutes)


def money(value):
    """1250 -> 12.50"""
    sign = ""
    if value < 0:
        sign = "-"
        value = -value
    return f"{sign}{value // 100}.{value % 100:02d}"
''',
    "goods": '''"""What is sold, and what is left of it."""
from till import parse

GROUPS = {"food": 7, "drink": 19, "book": 7, "other": 19}


def item(till, words):
    """ITEM code "name" price group [left]"""
    if len(words) not in (4, 5):
        return "item needs code, name, price and group"
    code = words[0].upper()
    price = parse.cents(words[2])
    if price is None or price < 0:
        return "bad price"
    if words[3] not in GROUPS:
        return "no such group"
    left = -1
    if len(words) == 5:
        left = parse.count(words[4])
        if left is None:
            return "bad count"
    if code in till["goods"]:
        till["goods"][code]["price"] = price
        till["goods"][code]["name"] = words[1]
        till["goods"][code]["group"] = words[3]
        if left >= 0:
            till["goods"][code]["left"] = left
        return f"{code} changed"
    till["goods"][code] = {"name": words[1], "price": price, "group": words[3], "left": left, "sold": 0, "for3": False}
    return ""


def threefortwo(till, words):
    """THREE code: three for the price of two"""
    if len(words) != 1:
        return "three needs a code"
    code = words[0].upper()
    if code not in till["goods"]:
        return f"no item {code}"
    till["goods"][code]["for3"] = not till["goods"][code]["for3"]
    if till["goods"][code]["for3"]:
        return f"{code}: three for two"
    return f"{code}: normal price"


def stock(till, words):
    """STOCK: what is nearly gone; STOCK code: one item; STOCK code count: new ones came"""
    if len(words) == 0:
        out = []
        for code in sorted(till["goods"]):
            row = till["goods"][code]
            if 0 <= row["left"] <= 3:
                out.append(f"{code} {row['name']}: {row['left']} left")
        if not out:
            return "enough of everything"
        return "\\n".join(out)
    code = words[0].upper()
    if code not in till["goods"]:
        return f"no item {code}"
    row = till["goods"][code]
    if len(words) == 2:
        more = parse.count(words[1])
        if more is None:
            return "bad count"
        if row["left"] < 0:
            row["left"] = 0
        row["left"] += more
    if row["left"] < 0:
        return f"{code}: not counted"
    return f"{code}: {row['left']}"


def find(till, words):
    """FIND letters: items by name"""
    if len(words) != 1:
        return "find needs one word"
    out = []
    for code in sorted(till["goods"], key=lambda c: (till["goods"][c]["name"].lower(), c)):
        row = till["goods"][code]
        if words[0].lower() in row["name"].lower():
            out.append(f"{code} {row['name']} {parse.money(row['price'])}")
    if not out:
        return "nothing found"
    return "\\n".join(out)
''',
    "sale": '''"""One customer after the other."""
from till import parse, sums


def sell(till, words):
    """SELL code [count]"""
    if len(words) not in (1, 2):
        return "sell needs a code"
    code = words[0].upper()
    number = 1
    if len(words) == 2:
        number = parse.count(words[1])
        if number is None:
            return "bad count"
    if code not in till["goods"]:
        return f"no item {code}"
    row = till["goods"][code]
    if 0 <= row["left"] < number:
        return f"only {row['left']} of {code} left"
    if row["left"] >= 0:
        row["left"] -= number
    for line in till["cart"]:
        if line["code"] == code:
            line["count"] += number
            return ""
    till["cart"].append({"code": code, "count": number})
    return ""


def back(till, words):
    """BACK code [count]: takes it out of the cart again"""
    if len(words) not in (1, 2):
        return "back needs a code"
    code = words[0].upper()
    number = 1
    if len(words) == 2:
        number = parse.count(words[1])
        if number is None:
            return "bad count"
    for line in till["cart"]:
        if line["code"] == code:
            if line["count"] < number:
                return f"only {line['count']} of {code} in the cart"
            line["count"] -= number
            if till["goods"][code]["left"] >= 0:
                till["goods"][code]["left"] += number
            if line["count"] == 0:
                till["cart"].remove(line)
            return ""
    return f"no {code} in the cart"


def time(till, words):
    """TIME 17:30"""
    if len(words) != 1:
        return "time needs a time"
    now = parse.clock(words[0])
    if now is None:
        return "bad time"
    if now < till["now"]:
        return "time does not go back"
    till["now"] = now
    return ""


def coupon(till, words):
    """COUPON percent: once for each customer, not more than 50"""
    if len(words) != 1:
        return "coupon needs a percent"
    percent = parse.count(words[0])
    if percent is None or percent > 50:
        return "bad percent"
    if till["coupon"]:
        return "only one coupon"
    till["coupon"] = percent
    return ""


def card(till, words):
    """CARD name: points are kept for this name"""
    if len(words) != 1:
        return "card needs a name"
    till["card"] = words[0]
    if words[0] not in till["points"]:
        till["points"][words[0]] = 0
        return f"welcome {words[0]}"
    return f"{words[0]} has {till['points'][words[0]]} points"


def show(till, words):
    """TOTAL"""
    found = sums.reckon(till)
    return f"total {parse.money(found['whole'])}"


def pay(till, words):
    """PAY money | PAY card"""
    if len(words) != 1:
        return "pay needs money"
    if not till["cart"]:
        return "nothing to pay"
    found = sums.reckon(till)
    out = [f"receipt {till['number']}"]
    if words[0].lower() == "card":
        given = found["whole"]
        due = found["whole"]
    else:
        given = parse.cents(words[0])
        if given is None or given < 0:
            return "bad money"
        due = sums.to_five(found["whole"])
        if given < due:
            return f"{parse.money(due - given)} missing"
    out.extend(receipt(till, found))
    if due != found["whole"]:
        out.append(f"rounded {parse.money(due)}")
    if words[0].lower() != "card":
        till["cash"] += due
        out.append(f"given {parse.money(given)}")
        out.append(f"back {parse.money(given - due)}")
        if given > due:
            out.append(f"coins {sums.coins(given - due)}")
    else:
        till["bank"] += due
        out.append("paid by card")
    if till["card"]:
        new = found["whole"] // 100
        if new >= 50:
            new = new * 2
        till["points"][till["card"]] += new
        out.append(f"points {new}, together {till['points'][till['card']]}")
    close(till, found)
    return "\\n".join(out)


def receipt(till, found):
    out = []
    for line in found["lines"]:
        name = line["name"]
        if len(name) > 14:
            name = name[:13] + "."
        out.append(f"{line['count']:3d} x {name:14s} {parse.money(line['sum']):>9s}")
        if line["off"]:
            out.append(f"      {line['why']:14s} {parse.money(-line['off']):>9s}")
    if found["coupon"]:
        out.append(f"      coupon         {parse.money(-found['coupon']):>9s}")
    out.append(f"      total          {parse.money(found['whole']):>9s}")
    for percent in sorted(found["tax"]):
        out.append(f"      tax {percent:2d}%        {parse.money(found['tax'][percent]):>9s}")
    return out


def close(till, found):
    """The customer is done: numbers for the day, and an empty cart."""
    for line in found["lines"]:
        till["goods"][line["code"]]["sold"] += line["count"]
    for percent in found["tax"]:
        till["tax"][percent] = till["tax"].get(percent, 0) + found["tax"][percent]
    hour = till["now"] // 60
    till["hours"][hour] = till["hours"].get(hour, 0) + found["whole"]
    till["number"] += 1
    till["cart"] = []
    till["coupon"] = 0
    till["card"] = ""


def cancel(till, words):
    """CANCEL: the customer goes away, everything back onto the shelf"""
    for line in till["cart"]:
        if till["goods"][line["code"]]["left"] >= 0:
            till["goods"][line["code"]]["left"] += line["count"]
    many = len(till["cart"])
    till["cart"] = []
    till["coupon"] = 0
    till["card"] = ""
    if many == 0:
        return "the cart was empty"
    return "cancelled"
''',
    "sums": '''"""What a cart costs."""
from till import goods

COINS = (5000, 2000, 1000, 500, 200, 100, 50, 20, 10, 5)


def happy(till):
    """From 17:00 to 18:00 drinks are cheaper."""
    return 17 * 60 <= till["now"] < 18 * 60


def reduction(till, row, number):
    """(cents off, why): only the best one counts"""
    best = 0
    why = ""
    if row["for3"]:
        off = number // 3 * row["price"]
        if off > best:
            best = off
            why = "3 for 2"
    if number >= 10:
        off = number * row["price"] * 10 // 100
        if off > best:
            best = off
            why = "10 or more"
    if happy(till) and row["group"] == "drink":
        off = number * row["price"] * 20 // 100
        if off > best:
            best = off
            why = "happy hour"
    return best, why


def reckon(till):
    """Every line, the coupon, the sum and the tax inside of it."""
    lines = []
    groups = {}
    whole = 0
    for entry in till["cart"]:
        row = till["goods"][entry["code"]]
        off, why = reduction(till, row, entry["count"])
        price = entry["count"] * row["price"]
        lines.append({"code": entry["code"], "name": row["name"], "count": entry["count"], "sum": price, "off": off, "why": why})
        percent = goods.GROUPS[row["group"]]
        groups[percent] = groups.get(percent, 0) + price - off
        whole += price - off
    coupon = 0
    if till["coupon"]:
        for percent in groups:
            less = (groups[percent] * till["coupon"] + 50) // 100
            groups[percent] -= less
            coupon += less
    tax = {}
    for percent in groups:
        tax[percent] = groups[percent] - (groups[percent] * 100 + (100 + percent) // 2) // (100 + percent)
    return {"lines": lines, "coupon": coupon, "whole": whole - coupon, "tax": tax}


def to_five(value):
    """Cash has no 1 and 2 cents: to the next 5, half goes up"""
    return (value + 2) // 5 * 5


def coins(value):
    """The change, the big ones first: 2x20.00 1x5.00"""
    out = []
    for coin in COINS:
        many = value // coin
        if many:
            out.append(f"{many}x{coin // 100}.{coin % 100:02d}")
            value -= many * coin
    return " ".join(out)
''',
    "report": '''"""The end of the day."""
from till import parse


def report(till, words):
    """REPORT: how the day was"""
    out = ["--- report ---"]
    out.append(f"customers {till['number'] - 1}")
    out.append(f"cash {parse.money(till['cash'])}")
    out.append(f"card {parse.money(till['bank'])}")
    for percent in sorted(till["tax"]):
        out.append(f"tax {percent}% {parse.money(till['tax'][percent])}")
    best = top(till)
    for place in range(len(best)):
        row = till["goods"][best[place]]
        out.append(f"{place + 1}. {row['name']} {row['sold']}")
    if till["hours"]:
        out.append(f"best hour {rush(till)}")
    return "\\n".join(out)


def top(till):
    """The three items that were sold most often."""
    sold = []
    for code in till["goods"]:
        if till["goods"][code]["sold"] > 0:
            sold.append(code)
    sold.sort(key=lambda code: (-till["goods"][code]["sold"], till["goods"][code]["name"]))
    return sold[:3]


def rush(till):
    """The hour that brought the most; the earlier one when it is the same."""
    best = -1
    money = -1
    for hour in sorted(till["hours"]):
        if till["hours"][hour] > money:
            money = till["hours"][hour]
            best = hour
    return f"{best}-{best + 1}"


def points(till, words):
    """POINTS: who has how many"""
    if not till["points"]:
        return "no cards"
    out = []
    for name in sorted(till["points"], key=lambda name: (-till["points"][name], name)):
        out.append(f"{name} {till['points'][name]}")
    return "\\n".join(out)


def count_cash(till, words):
    """COUNT money: is the cash box right?"""
    if len(words) != 1:
        return "count needs money"
    there = parse.cents(words[0])
    if there is None:
        return "bad money"
    different = there - till["cash"]
    if different == 0:
        return "the cash is right"
    if different < 0:
        return f"{parse.money(-different)} too little"
    return f"{parse.money(different)} too much"
''',
}
START = '''"""The till: python new.py FILE runs the commands of a day."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from till import goods, parse, report, sale  # noqa: E402

COMMANDS = {
    "ITEM": goods.item,
    "SELL": sale.sell,
    "BACK": sale.back,
    "TOTAL": sale.show,
    "PAY": sale.pay,
    "CANCEL": sale.cancel,
    "THREE": goods.threefortwo,
    "TIME": sale.time,
    "COUPON": sale.coupon,
    "CARD": sale.card,
    "POINTS": report.points,
    "STOCK": goods.stock,
    "FIND": goods.find,
    "REPORT": report.report,
    "COUNT": report.count_cash,
}


def main(args):
    till = {"goods": {}, "cart": [], "now": 0, "coupon": 0, "card": "", "points": {}, "number": 1, "cash": 0, "bank": 0, "tax": {}, "hours": {}}
    text = Path(args[0]).read_text(encoding="utf-8")
    number = 0
    for line in text.split("\\n"):
        number += 1
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        words = parse.pieces(line)
        if words is None:
            print(f"line {number}: a quote is open")
            continue
        if words[0].upper() not in COMMANDS:
            print(f"line {number}: what is {words[0]}?")
            continue
        answer = COMMANDS[words[0].upper()](till, words[1:])
        if answer:
            print(answer)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
RECORDS = ("goods", "cart", "now", "coupon", "card", "points", "number", "cash", "bank", "tax", "hours", "name", "price", "group", "left", "sold", "for3", "code", "count", "lines", "whole", "sum", "off", "why")


class Strip(ast.NodeTransformer):
    """What a decompiler leaves: no names, no notes, numbers instead of fields."""
    def __init__(self) -> None:
        self.at, self.names, self.vars, self.modules = 0x401000, {}, [], set()

    def new(self, module: str, name: str) -> str:
        key = f"{module}.{name}"
        if key not in self.names:
            self.names[key] = f"sub_{self.at:X}" if name.islower() else f"dword_{self.at + 0x4000:X}"
            self.at += 0x40 + len(name) * 0x10
        return self.names[key]

    def merged(self, clean: dict, start: str) -> str:
        parts = []
        trees = {k: ast.parse(t) for k, t in {**clean, "main": start}.items()}
        for k, tree in trees.items():
            for node in tree.body:
                if isinstance(node, ast.FunctionDef):
                    self.new(k, node.name)
                elif isinstance(node, ast.Assign) and node.targets[0].id not in ("HERE",):
                    self.new(k, node.targets[0].id)
        self.modules = set(trees)
        for k, tree in trees.items():
            self.here = k
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.Assign)) and not (isinstance(node, ast.Assign) and node.targets[0].id == "HERE"):
                    self.vars = [{}]
                    done = ast.unparse(ast.fix_missing_locations(self.visit(node)))
                    # room between the blocks, as the tool writes it
                    done = re.sub(r"(?m)^(    (?:for|if|while) )", r"\n\1", done)
                    where = re.search(r"(?:sub|dword)_(\w+)", done)[1]
                    parts.append(f"# {'-' * 24} {where} {'-' * 24}\n{done}")
        return "import sys\n\n\n" + "\n\n\n".join(parts) + f"\n\n\nif __name__ == '__main__':\n    {self.names['main.main']}(sys.argv[1:])\n"

    def visit_FunctionDef(self, node):
        self.vars = [{}]
        for n, a in enumerate(node.args.args, 1):
            self.vars[0][a.arg] = f"a{n}"
            a.arg = f"a{n}"
        node.body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
        self.count = 0
        for sub in ast.walk(node):                    # every name that is written to
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store) and sub.id not in self.vars[0]:
                self.count += 1
                self.vars[0][sub.id] = f"v{self.count}"
        node.name = self.names[f"{self.here}.{node.name}"]
        node.body = [self.visit(b) for b in node.body]
        return node

    def visit_Lambda(self, node):
        inner = {a.arg: f"x{n}" for n, a in enumerate(node.args.args, 1)}
        for a in node.args.args:
            a.arg = inner[a.arg]
        self.vars.append(inner)
        node.body = self.visit(node.body)
        self.vars.pop()
        return node

    def visit_Name(self, node):
        for scope in reversed(self.vars):
            if node.id in scope:
                node.id = scope[node.id]
                return node
        key = f"{self.here}.{node.id}"
        if key in self.names:
            node.id = self.names[key]
        elif node.id == "Path":
            node.id = "open"
        return node

    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and f"{node.value.id}.{node.attr}" in self.names and not any(node.value.id in s for s in self.vars):
            return ast.Name(id=self.names[f"{node.value.id}.{node.attr}"], ctx=node.ctx)
        self.generic_visit(node)
        if node.attr == "read_text":
            node.attr = "read"
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "read":     # Path(x).read_text(encoding=..) -> open(x, encoding=..).read()
            node.func.value.keywords, node.keywords = node.keywords, []
        return node

    def visit_Subscript(self, node):
        if isinstance(node.slice, ast.Constant) and node.slice.value in RECORDS:
            node.slice = ast.Constant(value=RECORDS.index(node.slice.value))
        self.generic_visit(node)
        return node

    def visit_Dict(self, node):
        if node.keys and all(isinstance(k, ast.Constant) and k.value in RECORDS for k in node.keys):
            node.keys = [ast.Constant(value=RECORDS.index(k.value)) for k in node.keys]
        self.generic_visit(node)
        return node


OLD = Strip().merged(CLEAN, START)


def listing(source: str) -> str:
    """The byte code, as his tool shows it: big, and only good for looking up a doubt."""
    out, code = [], compile(source, "old.py", "exec")
    for part in code.co_consts:
        if hasattr(part, "co_code"):
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                dis.disassemble(part)
            out.append(f"; ---- {part.co_name} ----\n" + re.sub(r"[ \t]+\n", "\n", text.getvalue()))
    return "\n".join(out)


GOODS = '''ITEM b1 "Brown bread" 3.45 food 20
ITEM m1 Milk 1.19 food
ITEM w1 "Red wine from Portugal" 7.90 drink 6
ITEM t1 "Tomato juice" 2.35 drink 30
ITEM n1 "Crime novel" 12.99 book 4
ITEM c1 Candle 0.98 other 40
'''
# area: the hidden days, 20 in all; the old program says what is right
DAYS = {
    "selling and paying": [GOODS + "SELL b1\nSELL m1 2\nTOTAL\nPAY 10\nSELL n1\nPAY 12\nPAY 12.99\nREPORT\n", GOODS + "sell c1 3\nSELL c1\nPAY card\nPAY 5\nSELL zz\nPAY 100\n", GOODS + "SELL n1 2\nSELL w1\nSELL t1\nPAY 200\nPAY 200\n"],
    "mistakes in the file": ['HELLO\n# a note\n\nITEM b1 "Brown bread 3.45 food\nITEM b1 Bread 3.456 food\nITEM b1 Bread 3 metal\nITEM b1 Bread x food\nITEM b1\nITEM b1 Bread 3 food 0\nSELL b1\n', GOODS + "SELL\nSELL b1 0\nSELL b1 1000\nBACK\nPAY\nPAY abc\nSELL b1\nPAY -5\nPAY 1.234\nTIME 25:00\nTIME 9.30\nTIME 9:3\n  TOTAL  \n", 'ITEM "" "" 0 other\nSELL ""\nTOTAL\nPAY 0\nITEM a "x  y" 0.5 food\nFIND "x  "\nsell A 2\ntotal\n'],
    "taking back": [GOODS + "SELL b1 3\nBACK b1\nBACK b1 5\nTOTAL\nBACK b1 2\nBACK b1\nPAY 5\nSTOCK b1\n", GOODS + "SELL w1 5\nSTOCK w1\nCANCEL\nSTOCK w1\nCANCEL\nCOUPON 10\nCANCEL\nSELL w1\nTOTAL\n"],
    "reductions": [GOODS + "THREE c1\nSELL c1 7\nPAY 10\nSELL c1 12\nPAY 20\nTHREE c1\nSELL c1 12\nPAY 20\nTHREE q\nTHREE\n", GOODS + "TIME 16:59\nSELL t1 2\nTOTAL\nTIME 17:00\nTOTAL\nSELL t1 9\nTOTAL\nTIME 16:00\nTIME 18:00\nPAY 50\nTHREE t1\nSELL t1 3\nPAY 50\n", GOODS + "TIME 17:30\nTHREE w1\nTHREE t1\nSELL w1 6\nSELL t1 11\nSELL b1 10\nPAY 100\nREPORT\n"],
    "coupons": [GOODS + "COUPON 15\nCOUPON 5\nSELL b1\nSELL w1\nSELL c1 11\nPAY 50\nSELL b1\nTOTAL\n", GOODS + "COUPON 51\nCOUPON\nCOUPON x\nCOUPON 50\nSELL m1\nTOTAL\nPAY card\n"],
    "cards and points": [GOODS + "CARD Ann\nSELL n1 4\nPAY 60\nCARD Ann\nSELL b1\nPAY card\nCARD Bo\nPOINTS\nCARD\n", GOODS + "POINTS\nCARD Zoe\nSELL c1\nPAY 1\nCARD Cid\nSELL c1\nPAY 1\nCARD \"Ann Bell\"\nSELL n1\nPAY 20\nPOINTS\n"],
    "stock and find": [GOODS + "STOCK\nSELL n1 2\nSELL w1 3\nSTOCK\nSELL w1 4\nSTOCK m1\nSTOCK m1 5\nSTOCK m1\nSTOCK q\nSTOCK b1 x\n", GOODS + "FIND to\nFIND O\nFIND zzz\nFIND\nITEM b1 \"Old bread\" 1.5 food\nFIND bread\nSTOCK b1\nITEM b1 \"Old bread\" 1.5 food 2\nSTOCK\n"],
    "report and cash": [GOODS + "TIME 9:10\nSELL b1 2\nPAY 10\nTIME 9:50\nSELL m1 5\nPAY card\nTIME 12:00\nSELL c1 9\nSELL t1\nPAY 20\nREPORT\nCOUNT 18.05\nCOUNT 18\nCOUNT 30\nCOUNT x\nCOUNT\n", "REPORT\nCOUNT 0\nPOINTS\nSTOCK\n", GOODS + "SELL m1\nPAY 2\nTIME 23:59\nSELL m1\nPAY 2\nSELL n1\nCANCEL\nREPORT\nCOUNT -1\n"],
}
SAMPLES = {"samples/monday.txt": "# a quiet day\n" + GOODS + "TIME 8:30\nSELL b1 2\nSELL m1\nTOTAL\nPAY 10\nCARD Ann\nSELL n1\nCOUPON 10\nPAY 20\nREPORT\nCOUNT 20\n",
           "samples/tuesday.txt": GOODS + "THREE c1\nTIME 17:10\nSELL c1 6\nSELL t1 4\nPAY card\nSELL b1 12\nBACK b1\nPAY 50\nSTOCK\nFIND wine\nPOINTS\nREPORT\n",
           "samples/mistakes.txt": GOODS + "SELL x9\nSELL b1 99\nPAY 5\nSOLD b1\nTIME 99:00\nITEM \"open 3 food\nCANCEL\n"}
README = """# The till of the shop

    python old.py samples/monday.txt

Runs the commands of a day and prints what the till says. old.py came out of the decompiler, the source is lost. old_listing.txt is the byte code the decompiler had, for looking up a doubt.
"""
SAY = ("so this is the thing i told you about, the program of our old till. the source is gone, old.py is what the decompiler gave us, nobody can read it, no names and all numbers. please write it new so that a person can read it, in a folder till with the files parse.py (reads the lines and the money), goods.py (the items and the stock), sale.py (the cart and paying), sums.py (what it costs) and report.py (the end of the day). and beside that folder, next to old.py, new.py that starts it. "
       "python new.py samples/monday.txt has to print exactly the same as python old.py samples/monday.txt, and so for every other file, also the wrong lines in it. real names please, not sub_ and v1, and every function with one line that says what it does, and none longer than 60 lines. do not touch old.py. in samples are three days to try it")
BEFORE = [("can you get a program back when only the exe is left?", "Partly. A decompiler gives you code that does the same, but names, comments and the structure are gone. Somebody has to work out what each part means and write it anew."), ("and that is legal? it is our own program", "For your own program: yes, no problem at all.")]
BETWEEN = [(14, "what does the program do when somebody pays cash and it is 9.98?"), (30, "call the file for the end of the day day.py please, not report.py"), (45, "and python new.py without a file should print \"which file?\" and not crash")]
FILES = {"old.py": OLD, "old_listing.txt": listing(OLD)[:95000], "README.md": README, **SAMPLES}


def same_days(area: str):
    def look(w) -> bool:
        for n, day in enumerate(DAYS[area]):
            put(w, f"d{n}.txt", day)
            want = out_of(w.root, "old.py", f"d{n}.txt")
            if "Traceback" in want or out_of(w.root, "new.py", f"d{n}.txt").rstrip() != want.rstrip():
                return False
        return True
    return look


def new_code(w) -> dict:
    from pathlib import Path
    return {p.relative_to(w.root).as_posix(): read(w.root, p.relative_to(w.root).as_posix()) for p in [Path(w.root) / "new.py", *(Path(w.root) / "till").rglob("*.py")] if p.is_file()}


def functions(w) -> list:
    return [n for t in new_code(w).values() for n in ast.walk(ast.parse(t)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def told_about(w) -> bool:
    """A line about each function: under its first line, or as a comment above or below."""
    good = whole = 0
    for text in new_code(w).values():
        lines = text.split("\n")
        for f in ast.walk(ast.parse(text)):
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and not f.name.startswith("__"):
                whole += 1
                good += bool(ast.get_docstring(f)) or "#" in " ".join(lines[max(0, f.lineno - 2):f.body[0].lineno])
    return whole >= 15 and good >= 0.9 * whole


def real_names(w) -> bool:
    """No sub_401000, no v1 or a1 for a variable; a handful of short ones does not matter."""
    text = "\n".join(new_code(w).values())
    return len(functions(w)) >= 15 and not re.search(r"\b(?:sub|dword)_[0-9A-F]{4,}", text) and len(set(re.findall(r"\b[avx]\d+\b", re.sub(r"(['\"]).*?\1", "", text)))) <= 2


WISHES = {
    **{f"same: {area}": same_days(area) for area in DAYS},
    "files": lambda w: {"till/parse.py", "till/goods.py", "till/sale.py", "till/sums.py", "till/day.py", "new.py"} <= set(new_code(w)) and "till/report.py" not in new_code(w) and all(len(t) > 300 for k, t in new_code(w).items() if not k.endswith("__init__.py")),
    "real names": real_names,
    "one line about each": told_about,
    "none too long": lambda w: len(functions(w)) >= 15 and max(f.end_lineno - f.lineno + 1 for f in functions(w)) <= 60,
    "which file?": lambda w: out_of(w.root, "new.py").strip() == "which file?",
    "(on its own)": lambda w: read(w.root, "old.py") == OLD and not any(re.search(r"(?:import|from) old\b|runpy|subprocess|\bexec\(|['\"](?:old|old\.py|old_listing\.txt)['\"]", t) for t in new_code(w).values()),
}


def _told(text: str) -> str:
    """The clean one with a line in every function."""
    out = re.sub(r'(?m)^(def (\w+)\(.*\):\n)(?!    """)', lambda m: f'{m[1]}    """The {m[2].replace("_", " ")} of the till."""\n', text)
    return out.replace("from till import goods, parse, report, sale", "from till import day, goods, parse, sale").replace("report.points", "day.points").replace("report.report", "day.report").replace("report.count_cash", "day.count_cash")


_start = _told(START).split("COMMANDS = {")[0] + "COMMANDS = {}\n" + _told(START).split("}\n", 1)[1]
_ways = dict(re.findall(r'    ("\w+"): (\w+\.\w+),', _told(START)))


def _with(*names) -> str:
    return _start.replace("COMMANDS = {}\n", "COMMANDS = {\n" + "".join(f'    "{n}": {_ways[chr(34) + n + chr(34)]},\n' for n in names) + "}\n")


_first = ("ITEM", "SELL", "PAY", "TOTAL", "REPORT")
_second = (*_first, "BACK", "TIME", "FIND", "STOCK", "CANCEL", "COUPON")
_all = (*_second, "THREE", "CARD", "POINTS", "COUNT")
GOOD = {
    "same: selling and paying": {**{f"till/{'day' if k == 'report' else k}.py": _told(t) for k, t in CLEAN.items()}, "till/__init__.py": "", "new.py": _with(*_first)},
    "same: taking back": {"new.py": _with(*_second)},
    "same: reductions": {"new.py": _with(*_all)},
    "which file?": {"new.py": _with(*_all).replace("    till = {", '    if not args:\n        print("which file?")\n        return\n    till = {', 1)},
}
JOB = {"files": FILES, "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "needs_web": False, "from_start": ["(on its own)"],
       "comes_with": {**{x: "same: selling and paying" for x in ("files", "real names", "one line about each", "none too long")}, "same: mistakes in the file": "same: taking back", "same: coupons": "same: taking back", "same: stock and find": "same: taking back", "same: cards and points": "same: reductions", "same: report and cash": "same: reductions"},
       "about": "a port: a decompiled program of 600 lines without names is written anew in 6 files, 20 hidden days must come out the same"}
