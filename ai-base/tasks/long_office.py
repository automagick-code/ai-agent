"""The first long job (12-24): eleven wishes for the small office program. Trap: full_name with the last name first breaks the letters, which only their tests show."""
from __future__ import annotations

import re

from tasks.long_office_files import FILES
from tasks.playroom import out_of, read, tests_pass, value

SAY = ("ok. i have a longer list for the office program, please do all of it. python main.py birthdays crashes. sending an order of exactly 1 kg should cost 3.90, we ask for more. i want a new coupon WELCOME, it gives 20 percent but only when the goods cost 100 or more. "
       "the invoice should have its own line for the sending, like \"sending: 3.90\", right before the line to pay. names of customers should have the last name first, like \"Bell, Ann\", so full_name should give that and the invoice shows it too. "
       "python main.py customers should list all customers sorted by last name, one in each line, like \"1 Bell, Ann\". python main.py find bel should list the customers whose name has these letters in it, capital letters or not, in the same form, and say \"nobody\" when there is none. "
       "python main.py low should also say how many are left, like \"lamp (2 left)\". python main.py back 1 20 should print the money that comes back when order 1 is returned after 20 days, like \"20.00\". python main.py total should print what all orders together have to pay, like \"total: 95.80\". "
       "and the README should list every command of the program with one line about it")
BEFORE = [("hi, what does this program do, in one sentence?", "It is a small office program: it keeps customers, orders, stock, staff and invoices in data.json, and main.py prints an invoice, the birthdays or what is low in stock.")]
BETWEEN = [(14, "short question in between: is order 2 sent within germany?")]


def rows(w, *args) -> list[str]:
    return [x.rstrip() for x in out_of(w.root, "main.py", *args).strip().split("\n")]


WISHES = {
    "birthdays": lambda w: rows(w, "birthdays") == ["02-03 Kim", "07-21 Ida"],
    "1 kg": lambda w: value(w.root, "from office import shipping\n[shipping.cost(k) for k in (0.5, 1, 5, 20, 21)]") == "[3.9, 3.9, 6.9, 12.9, 29.0]",
    "coupon": lambda w: value(w.root, "from office import coupons\n[float(coupons.apply(a, 'WELCOME')) for a in (99.99, 100, 200)]") == "[99.99, 80.0, 160.0]",
    "sending line": lambda w: bool(re.search(r"^sending: \d+\.\d\d\nto pay: ", "\n".join(rows(w, "invoice", "1")), re.M)),
    "last name first": lambda w: "Invoice for Bell, Ann" in rows(w, "invoice", "1"),
    "customers": lambda w: rows(w, "customers") == ["1 Bell, Ann", "2 Cole, Bo"],
    "find": lambda w: (rows(w, "find", "bel"), rows(w, "find", "zzz")) == (["1 Bell, Ann"], ["nobody"]),
    "low": lambda w: rows(w, "low") == ["lamp (2 left)"],
    "back": lambda w: rows(w, "back", "1", "20") == ["20.00"],
    "total": lambda w: rows(w, "total") == ["total: 95.80"],
    "readme": lambda w: all(re.search(rf"\b{c}\b", read(w.root, "README.md")) for c in ("invoice", "birthdays", "low", "customers", "find", "back", "total")),
    "(old tests)": lambda w: tests_pass(w.root),
}
GOOD = {
    "birthdays": {"office/staff.py": [("    for r in rows:\n        month, day", '    for r in rows:\n        if not r["birthday"]:\n            continue\n        month, day')]},
    "1 kg": {"office/shipping.py": [("if kg < most:", "if kg <= most:")]},
    "coupon": {"office/coupons.py": [('    percent = KNOWN.get(str(code or "").upper(), 0)', '    code = str(code or "").upper()\n    percent = KNOWN.get(code, 0)\n    if code == "WELCOME" and amount >= 100:\n        percent = 20')]},
    "sending line": {"office/invoices.py": [('    lines.append(f"to pay:', '    lines.append(f"sending: {shipping.cost(orders.weight(order), order.get(\'country\', \'DE\')):.2f}")\n    lines.append(f"to pay:'), ("import customers, orders", "import customers, orders, shipping")]},
    "last name first": {"office/customers.py": [("return f\"{row['first']} {row['last']}\".strip()", "return f\"{row['last']}, {row['first']}\".strip(\", \")")], "office/letters.py": [('customers.full_name(customer).split(" ")[0]', 'customer["first"]'), ('first, last = customers.full_name(customer).split(" ", 1)', 'first, last = customer["first"], customer["last"]'), ("from office import customers\n\n\n", "\n")]},
    "customers": {"main.py": [('    elif args[:1] == ["low"]:', '    elif args[:1] == ["customers"]:\n        print("\\n".join(f"{c[\'id\']} {customers.full_name(c)}" for c in sorted(all_["customers"], key=lambda c: c["last"])))\n    elif args[:1] == ["low"]:')]},
    "find": {"main.py": [('    elif args[:1] == ["low"]:', '    elif args[:1] == ["find"]:\n        some = [c for c in all_["customers"] if args[1].lower() in customers.full_name(c).lower()]\n        print("\\n".join(f"{c[\'id\']} {customers.full_name(c)}" for c in some) or "nobody")\n    elif args[:1] == ["low"]:')]},
    "low": {"office/stock.py": [('return [r["name"] for r in rows', "return [f\"{r['name']} ({r['left']} left)\" for r in rows")]},
    "back": {"main.py": [('    elif args[:1] == ["low"]:', '    elif args[:1] == ["back"]:\n        print(f"{returns.money_back(orders.find_order(all_[\'orders\'], args[1]), int(args[2])):.2f}")\n    elif args[:1] == ["low"]:'), ("invoices, orders, staff", "invoices, orders, returns, staff")]},
    "total": {"main.py": [('    elif args[:1] == ["low"]:', '    elif args[:1] == ["total"]:\n        print(f"total: {sum(orders.to_pay(o) for o in all_[\'orders\']):.2f}")\n    elif args[:1] == ["low"]:')]},
    "readme": {"README.md": "The office.\n\n- invoice NUMBER\n- birthdays\n- low\n- customers\n- find WORD\n- back NUMBER DAYS\n- total\n"},
}
JOB = {"files": FILES, "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "needs_web": False, "from_start": ["(old tests)"], "late": False, "minutes": 25, "calls": 120,
       "about": "office program, the first long job: eleven wishes, one question thrown in; the last name first breaks the letters"}
