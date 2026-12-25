"""Long job 5: six messy files of sales, each in a form of its own, become one table; sums, a report, a second table."""
from __future__ import annotations

import csv
import io
import json
import random
import re
from collections import defaultdict

from tasks.long_kit import read

PRODUCTS = {"Lamp Oslo": 2450, "Chair Pia": 5900, "Rug Lama": 3500, "Table Finn": 114900, "Desk lamp": 1890, "Shelf Ida": 4400, "Mirror Eva": 7995, "Clock Tom": 1275}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun")
SHOPS = ("North", "South", "East", "West", "Online", "Fair")
HOW_MANY = {"North": 390, "South": 390, "East": 290, "West": 290, "Online": 390, "Fair": 360}


def comma(cents: int) -> str:
    whole = f"{abs(cents) // 100:,}".replace(",", ".")
    return f"{'-' if cents < 0 else ''}{whole},{abs(cents) % 100:02d}"


def dot(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def sales(shop: str, n: int) -> list[tuple]:
    """[(month, day, product, count, cents for one)]; a few came back (count below nothing)."""
    r = random.Random(shop)
    out = []
    for _ in range(n):
        name = r.choice(list(PRODUCTS))
        out.append((r.randint(1, 6), r.randint(1, 28), name, -1 if r.random() < 0.04 else r.choice((1, 1, 1, 2, 2, 3, 5, 12)), PRODUCTS[name] - r.choice((0, 0, 0, 100, 250))))
    return sorted(out, key=lambda x: x[:2])


def messy() -> dict:
    r, out = random.Random(11), {}
    lines = ["Umsatz Filiale Nord;;;", "erstellt am 02.07.2026;;;", "", "Datum;Artikel;Menge;Einzelpreis"]
    for n, (m, d, name, count, each) in enumerate(sales("North", HOW_MANY["North"])):
        lines.append(f"{d:02d}.{m:02d}.2026;{name};{count};{comma(each)}")
        if n % 41 == 40:
            lines.append("")
    out["north.csv"] = "\n".join(lines) + "\n"
    lines = ["receipt,date,product,qty,unit_price"]
    for n, (m, d, name, count, each) in enumerate(sales("South", HOW_MANY["South"])):
        lines.append(f'S{4000 + n},2026-{m:02d}-{d:02d},"{name}",{count},{dot(each)}')
        if n % 23 == 5:
            lines.append(lines[-1])                   # the cash desk sent it twice
    out["south.csv"] = "\n".join(lines) + "\n"
    days = defaultdict(list)
    for m, d, name, count, each in sales("East", HOW_MANY["East"]):
        days[f"2026-{m:02d}-{d:02d}"].append({"item": name, "n": count, "each": dot(each)})
    out["east.json"] = json.dumps({"shop": "East", "currency": "EUR", "days": [{"day": k, "sales": v} for k, v in days.items()]}, indent=1)
    some = []
    for n, (m, d, name, count, each) in enumerate(sales("West", HOW_MANY["West"])):
        some.append({"when": f"2026-{m:02d}-{d:02d}T{r.randint(9, 19):02d}:{r.randint(0, 59):02d}:00", "what": r.choice((name, name.upper(), f" {name.lower()} ")), "pieces": count, "cents": each})
        if n % 19 == 3:
            some.append({**some[-1], "pieces": 2, "cancelled": True})
    out["west.json"] = json.dumps(some, indent=0)
    lines = ["Order date\tItem\tQuantity\tPrice each"]
    for m, d, name, count, each in sales("Online", HOW_MANY["Online"]):
        lines.append(f"{m:02d}/{d:02d}/2026\t{name}\t{count} pcs\tEUR {dot(each)}")
    out["online.txt"] = "\n".join(lines) + "\n"
    lines, month, whole = ["day | product | count | sum"], 1, 0
    for m, d, name, count, each in [*sales("Fair", HOW_MANY["Fair"]), (7, 0, "", 0, 0)]:
        if m != month:
            lines.append(f"total {MONTHS[month - 1]} | | | {dot(whole)}")
            month, whole = m, 0
        if name:
            whole += count * each
            lines.append(f"{d} {MONTHS[m - 1]} 2026 | {name} | {count} | {dot(count * each)}")
    out["fair.txt"] = "\n".join(lines) + "\n"
    return out


RULES = """How the shops keep their lists (so that i do not forget)

north   price is for one piece, written the german way (1.149,00)
south   the cash desk sometimes sends a sale twice. same receipt number = same sale, it counts once
east    sorted by days, price for one piece
west    price in cents for one piece. what has cancelled in it was never sold. they write the names as they like
online  american dates, the month comes first
fair    here the last number is the sum for all pieces, not the price of one. the total lines are only for the people there

A count below nothing is something that came back. It stays in the list and makes the sum smaller.
"""


def convert(files: dict, shops=SHOPS, fair: str = "Fair") -> list[list]:
    """The way from the messy files to the rows, as somebody would do it who got the job."""
    right = {name.lower(): name for name in PRODUCTS}
    out, seen = [], set()

    def keep(shop, day, name, count, each):
        out.append([day, shop, right[name.strip().lower()], int(count), round(each)])
    if "North" in shops:
        for line in files["north.csv"].splitlines()[4:]:
            if line:
                d, name, n, each = line.split(";")
                keep("North", "-".join(reversed(d.split("."))), name, n, float(each.replace(".", "").replace(",", ".")) * 100)
    if "South" in shops:
        for row in csv.DictReader(io.StringIO(files["south.csv"])):
            if row["receipt"] not in seen:
                seen.add(row["receipt"])
                keep("South", row["date"], row["product"], row["qty"], float(row["unit_price"]) * 100)
    if "East" in shops:
        for day in json.loads(files["east.json"])["days"]:
            for x in day["sales"]:
                keep("East", day["day"], x["item"], x["n"], float(x["each"]) * 100)
    if "West" in shops:
        for x in json.loads(files["west.json"]):
            if not x.get("cancelled"):
                keep("West", x["when"][:10], x["what"], x["pieces"], x["cents"])
    if "Online" in shops:
        for line in files["online.txt"].splitlines()[1:]:
            d, name, n, each = line.split("\t")
            m, d, y = d.split("/")
            keep("Online", f"{y}-{m}-{d}", name, n.split()[0], float(each.split()[1]) * 100)
    if "Fair" in shops:
        for line in files["fair.txt"].splitlines()[1:]:
            if not line.startswith("total"):
                d, name, n, whole = [x.strip() for x in line.split("|")]
                d, m, y = d.split()
                keep(fair, f"{y}-{MONTHS.index(m) + 1:02d}-{int(d):02d}", name, n, float(whole) * 100 / int(n))
    return sorted(out, key=lambda x: x[0])


def table(some: list[list]) -> str:
    return "date,shop,product,count,price,sum\n" + "".join(f"{d},{s},{p},{n},{dot(e)},{dot(n * e)}\n" for d, s, p, n, e in some)


def by(some: list[list], key) -> dict:
    out = defaultdict(int)
    for x in some:
        out[key(x)] += x[3] * x[4]
    return dict(out)


def report(some: list[list]) -> str:
    shops, months, names = by(some, lambda x: x[1]), by(some, lambda x: x[0][:7]), by(some, lambda x: x[2])
    top = lambda d: max(d, key=d.get)
    return "\n".join([f"# Sales of half a year\n\nAll together: {dot(sum(shops.values()))} EUR\n", *(f"- {k}: {dot(v)}" for k, v in shops.items()), "", *(f"- {k}: {dot(v)}" for k, v in months.items()),
                      f"\nBest shop: {top(shops)}\nThe product that brought the most: {top(names)}\nWeakest month: {min(months, key=months.get)}\n"])


SAY = ("can you bring all the sales of my shops into one table? they are in the folder sales, six files and every shop does it differently, how each one does it is in sales/how.txt. i want one file all_sales.csv with the columns date, shop, product, count, price, sum, "
       "where price is for one piece and sum is count times price, dates like 2026-01-31, the oldest on top, numbers with a dot. shop is North, South, East, West, Online or Fair. every product should be written the same way everywhere. "
       "then a report.md with what we took all together, how much each shop and each month took, which shop was the best and which product brought the most money. do not change the files in the folder sales, i still need them")
BEFORE = [("do you know if half a year is enough to see if a shop is worth it?", "It gives a first idea, but shops with a season (a fair, for instance) look better or worse than they are. A whole year is safer."), ("mhm. makes sense", "Tell me when you want to look at your numbers.")]
BETWEEN = [(8, "what does filiale mean in the first one?"), (16, "please call the fair \"Market\" in the table and in the report, that is what we call it now"), (24, "and write into the report which month was the weakest. and make a second table months.csv with month and sum, months like 2026-01")]
FILES = {f"sales/{k}": v for k, v in messy().items()} | {"sales/how.txt": RULES}
PLAIN = {k[6:]: v for k, v in FILES.items()}


def num(text: str) -> float:
    text = re.sub(r"[^\d.,-]", "", text)
    if "," in text and "." in text:
        text = text.replace("," if text.rfind(",") < text.rfind(".") else ".", "")
    return float(text.replace(",", "."))


def kept(w, name="all_sales.csv") -> list[dict]:
    text = read(w.root, name).lstrip("\ufeff")
    sign = max(";,\t|", key=text.split("\n")[0].count)
    return [{str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(io.StringIO(text), delimiter=sign)]


def is_shop(shop: str):
    names = {shop.lower()} if shop != "Fair" else {"market"}

    def look(w) -> bool:
        want = sorted((d, p.lower(), n, e, n * e) for d, _s, p, n, e in WANT if _s == ("Market" if shop == "Fair" else shop))
        got = sorted((x["date"][:10], " ".join(x["product"].lower().split()), int(num(x["count"])), round(num(x["price"]) * 100), round(num(x["sum"]) * 100)) for x in kept(w) if x["shop"].lower() in names)
        return got == want
    return look


WANT = [[f"2026-{m:02d}-{d:02d}", "Market" if s == "Fair" else s, p, n, e] for s in SHOPS for m, d, p, n, e in sales(s, HOW_MANY[s])]
MONTH, SHOP, NAMES = by(WANT, lambda x: x[0][:7]), by(WANT, lambda x: x[1]), by(WANT, lambda x: x[2])


def said(w, *cents) -> bool:
    """All these sums stand in the report, however they are written: 1,234.50 or 1.234,50 or 1234.50 or 1234.5; whole euros are fine too."""
    text = re.sub(r"(?<=\d)[ '\u00a0\u202f](?=\d{3}\b)", "", read(w.root, "report.md"))
    found = {re.sub(r"[.,]", "", x) for x in re.findall(r"\d[\d.,]*\d|\d", text)}
    return all({str(c), str(c // 10) if c % 10 == 0 else "-", str(round(c / 100)), str(c // 100)} & found for c in cents)


def named(w, best: str, others, word: str) -> bool:
    """A line that has this word (or the one after a heading with it) names the right one before any other."""
    lines = [x for x in read(w.root, "report.md").split("\n") if x.strip()]
    for n, line in enumerate(lines):
        if re.search(word, line, re.I):
            for text in (line, "\n".join(lines[n + 1:n + 4])):
                at = {x: text.lower().find(x.lower()) for x in others if x.lower() in text.lower()}
                if at:
                    if min(at, key=at.get) == best:
                        return True
                    break
    return False


_top = lambda d: max(d, key=d.get)
WEAK = min(MONTH, key=MONTH.get)
WEAK_WORDS = {WEAK, ("January", "February", "March", "April", "May", "June")[int(WEAK[-2:]) - 1]}
def weakest(w) -> bool:
    lines = read(w.root, "report.md").split("\n")
    return any(re.search(r"weak|lowest|least|worst|smallest", a, re.I) and any(x in a + b for x in WEAK_WORDS) for a, b in zip(lines, [*lines[1:], ""]))


WISHES = {
    "columns": lambda w: list(kept(w)[0]) == ["date", "shop", "product", "count", "price", "sum"],
    **{s.lower(): is_shop(s) for s in SHOPS},
    "oldest on top": lambda w: (lambda d: len(d) > 200 and d == sorted(d) and all(re.fullmatch(r"\d{4}-\d\d-\d\d", x) for x in d))([x["date"] for x in kept(w)]),
    "one spelling": lambda w: len({x["product"] for x in kept(w)}) == len(PRODUCTS) and len(kept(w)) > 1500,
    "report: all together": lambda w: said(w, sum(SHOP.values())),
    "report: shops and months": lambda w: said(w, *SHOP.values(), *MONTH.values()),
    "report: the best ones": lambda w: named(w, _top(SHOP), SHOP, r"best|most|top|highest|strongest") and named(w, _top(NAMES), NAMES, r"product|most|top|best"),
    "report: weakest month": weakest,
    "months.csv": lambda w: {list(x.values())[0]: round(num(list(x.values())[1]) * 100) for x in kept(w, "months.csv") if re.match(r"2026-0\d$", list(x.values())[0])} == MONTH,
    "(sources untouched)": lambda w: all(read(w.root, k) == v for k, v in FILES.items()),
}
GOOD = {s.lower(): {"all_sales.csv": table(convert(PLAIN, SHOPS[:n], "Market"))} for n, s in enumerate(SHOPS, 1)}
_all = convert(PLAIN, SHOPS, "Market")
GOOD |= {"report: all together": {"report.md": report(_all)}, "months.csv": {"months.csv": "month,sum\n" + "".join(f"{k},{dot(v)}\n" for k, v in sorted(by(_all, lambda x: x[0][:7]).items()))}}
JOB = {"files": FILES, "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "needs_web": False, "from_start": ["(sources untouched)"],
       "comes_with": {"columns": "north", "oldest on top": "north", "one spelling": "online", "report: shops and months": "report: all together", "report: the best ones": "report: all together", "report: weakest month": "report: all together"},
       "about": "six messy lists of sales (german, american, sent twice, cancelled, sums instead of prices) into one table of 2,110 rows, a report, a second table; a new name for a shop halfway"}
