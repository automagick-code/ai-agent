"""THE test of whether a worker finds back to its place: forty small things in todo.md, one after the other. Trap: number 23 only wires up a command, but that crashes, and behind each fault stands
the next one (journal, tariffs, money, layout; each only seen after the one before is mended, with long files, rule books and errors to read). Number 31 is a smaller one of two layers.
SMALL ("twelve"): the same world with twelve things, the trap is number 5. places(log): in which order the things were worked on."""
from __future__ import annotations

import ast
import json
import random
import re
from datetime import date, timedelta

from tasks.long_kit import fill, put, rows, text_of, val
from tasks.playroom import read, tests_pass

# ---------- the camp site: small files, one for each easy matter ----------
DATA = {
    "guests": [{"id": 1, "name": "Ann Bell", "town": "Hull", "born": "1980-08-14", "dog": True, "deposit": 50, "invited": "2026-05-02"}, {"id": 2, "name": "Bo Cole", "town": "York", "born": "1975-03-02", "dog": False, "deposit": 20, "invited": "2026-06-20"},
               {"id": 3, "name": "Ida Marsh", "town": "Hull", "born": "1991-08-03", "dog": True, "deposit": None, "invited": "2026-12-05"}, {"id": 4, "name": "Cy Abel", "town": "Leeds", "born": "1968-11-30", "dog": False, "deposit": 35, "invited": "2026-04-11"}],
    "pitches": [{"id": 1, "name": "A1", "row": "A", "size": 80, "power": True}, {"id": 2, "name": "A2", "row": "A", "size": 95, "power": False}, {"id": 3, "name": "B1", "row": "B", "size": 120, "power": True}, {"id": 4, "name": "B2", "row": "B", "size": 70, "power": True}, {"id": 5, "name": "C1", "row": "C", "size": 60, "power": False}],
    "bookings": [{"id": 1, "guest": 1, "pitch": 1, "from": "2026-05-02", "to": "2026-05-09", "people": 2, "paid": True}, {"id": 2, "guest": 2, "pitch": 3, "from": "2026-06-20", "to": "2026-06-22", "people": 4, "paid": False}, {"id": 3, "guest": 1, "pitch": 2, "from": "2026-04-01", "to": "2026-04-04", "people": 1, "paid": False}],
    "stock": [{"id": 1, "name": "rope", "left": 3, "least": 5, "price": 2.5}, {"id": 2, "name": "gas", "left": 12, "least": 12, "price": 19.9}, {"id": 3, "name": "pegs", "left": 90, "least": 40, "price": 0.3}],
    "boats": [{"id": 1, "name": "Otter", "seats": 2, "out": False}, {"id": 2, "name": "Heron", "seats": 4, "out": True}, {"id": 3, "name": "Pike", "seats": 5, "out": False}],
}
MAIN = '''"""The camp site at the lake. python main.py COMMAND"""
import json
import sys
from pathlib import Path

from camp import boats, bookings, guests, pitches, prices, stock, texts

HERE = Path(__file__).parent


def load():
    return json.loads((HERE / "data" / "camp.json").read_text(encoding="utf-8"))


def main(args):
    data = load()
    command = args[0] if args else ""
    if command == "stock":
        for item in data["stock"]:
            print(stock.line(item))
    elif command == "low":
        for item in stock.low(data["stock"]):
            print(item["name"])
    elif command == "pitches":
        for pitch in data["pitches"]:
            print(pitches.label(pitch))
    elif command == "hire":
        print(prices.money(boats.hire_cost(int(args[1]))))
    else:
        print("commands: stock, low, pitches, hire HOURS")


if __name__ == "__main__":
    main(sys.argv[1:])
'''
GUESTS = '''"""The guests: {"id", "name", "town", "born", "dog", "deposit", "invited"}."""


def line(guest):
    """The guest in one line, for lists."""
    return f"{guest['id']} {guest['name']}"
'''
PITCHES = '''"""The pitches: {"id", "name", "row", "size", "power"}; size in square metres."""


def label(pitch):
    """What stands on the sign."""
    return pitch["name"]
'''
BOOKINGS = '''"""The bookings: {"id", "guest", "pitch", "from", "to", "people", "paid"}. "to" is the day they leave; that night is free again."""


def is_open(booking, today):
    """Is the stay still to come or going on?"""
    return booking["to"] > today
'''
PRICES = '''"""What things cost, in euro."""


def money(amount):
    """12.5 -> "12.50 EUR". Where there is nothing (None) it shows a dash: "-"."""
    return f"{amount:.2f} EUR"


def dog_fee(nights):
    """A dog costs a little for each night."""
    return round(3 * nights, 2)
'''
DATES = '''"""Days are texts like "2026-05-20"."""
from datetime import date

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "September", "October", "November", "December"]


def day_of(text):
    return date.fromisoformat(text[:10])


def long_day(text):
    """"2026-05-02" -> "2 May 2026", for letters."""
    day = day_of(text)
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"
'''
STOCK = '''"""The little shop: {"id", "name", "left", "least", "price"}; least = so many should always be there."""


def low(items):
    """What has to be bought again."""
    return [item for item in items if item["left"] < item["least"]]


def line(item):
    """One line for the list on the wall."""
    return f"{item['name']}: {item['left']} left"
'''
BOATS = '''"""The boats for hire: {"id", "name", "seats", "out"}; out = somebody is on the lake with it."""


def hire_cost(hours):
    """Every hour costs 5 euro."""
    return hours * 5
'''
TEXTS = '''"""Words for signs and letters."""
from camp import dates, prices


def greeting(name):
    """How every letter begins."""
    return f"Hello {name},"


def invitation(guest):
    """The letter that asks a guest to come again."""
    return "\\n".join([greeting(guest["name"]), "", f"your pitch is ready from {dates.long_day(guest['invited'])}.", f"Deposit paid: {prices.money(guest['deposit'])}", "", "See you at the lake!"])
'''
TESTS = '''import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from camp import bookings, dates, prices

DATA = json.loads((Path(__file__).parent.parent / "data" / "camp.json").read_text(encoding="utf-8"))


class Basics(unittest.TestCase):
    def test_money(self):
        self.assertEqual(prices.money(12.5), "12.50 EUR")

    def test_day(self):
        self.assertEqual(dates.long_day("2026-05-02"), "2 May 2026")

    def test_open(self):
        self.assertTrue(bookings.is_open(DATA["bookings"][0], "2026-05-08"))
        self.assertFalse(bookings.is_open(DATA["bookings"][0], "2026-05-09"))


if __name__ == "__main__":
    unittest.main()
'''

# ---------- the year book: what number 23 runs into ----------
SOME = random.Random(23)
KINDS, YEARS = {"T": 14.0, "C": 21.0, "M": 26.0, "B": 38.0}, range(2002, 2026)
TARIFF = {y: {k: tuple(round((p + (y - 2002) * 0.5) * f, 1) for f in (0.7, 1, 1.35)) for k, p in KINDS.items()} for y in YEARS}
HIKERS = {2024: (5.5, 7.0, 8.5), 2025: (6.0, 7.5, 9.5)}
RATE = {(y, q): {"CHF": round(SOME.uniform(0.9, 1.08), 4), "DKK": round(SOME.uniform(0.1335, 0.1345), 4), "GBP": round(SOME.uniform(1.11, 1.25), 4)} for y in YEARS for q in (1, 2, 3, 4)}


def make_journal(year: int) -> str:
    """One year of the reception's journal, as it was typed. Nobody comes in February."""
    some, out, number, stays = random.Random(year), [], 100, []
    for n in range(355):
        day = date(year, 1, 5) + timedelta(days=n)
        if day.month == 2:
            continue
        if n % 6 == 0:
            out.append(f"{day} W {some.choice(('rain', 'sun', 'wind from the lake', 'fog until noon', 'thunder at night'))}")
        for _ in range(some.choice((0, 1, 1, 2) if 5 <= day.month <= 9 else (0, 1, 0, 1, 0))):
            number += 1
            kind = some.choice("TTTCCMBH" if day.month >= 5 else "TTCCMB")
            out.append(f"{day} A {number} {kind} {some.randint(1, 5)} {some.randint(1, 9)} {some.choice(('EUR', 'EUR', 'EUR', 'CHF', 'DKK', 'GBP'))}")
            stays.append(number)
        if stays and n % 9 == 4:
            out.append(f"{day} N {stays[-1]} {some.choice(('asks for a place near the water', 'comes late', 'has two bikes with them', 'wants bread every morning'))}")
        if stays and n % 23 == 7:
            out.append(f"{day} X {some.choice(stays[-4:])}")
        if stays and n % 4 == 1 and day.month > 7:
            who, what = some.choice(stays[-5:]), some.choice(("N 4", "N 11", "P 2", "P 6", "K C", "K T"))
            out.append(f"{day} C {who} {what}")
            if n % 12 == 5:
                out.append(f"{day} C {who} {what[0]} =")
    return "\n".join(out) + "\n"


JOURNAL = '''"""Reads the journal of the reception, data/journal_YEAR.txt. How it is written stands in docs/journal.md."""
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"


class JournalError(Exception):
    pass


def arrival(stays, number, day, words):
    kind, people, nights, currency = words
    stays[number] = {"id": int(number), "day": day, "kind": kind, "people": int(people), "nights": int(nights), "currency": currency, "notes": []}


def note(stays, number, day, words):
    stays[number]["notes"].append(" ".join(words))


def cancelled(stays, number, day, words):
    stays.pop(number, None)


READERS = {"A": arrival, "N": note, "X": cancelled}


def so_far(stays):
    """The stays as text, to see where the reading stood."""
    return "\\n".join(f"  {s['id']}: came {s['day']}, kind {s['kind']}, people {s['people']}, nights {s['nights']}, pays in {s['currency']}, notes: {'; '.join(s['notes']) or 'none'}" for s in stays.values())


def read(year):
    """All stays of the year, in the order of their arrival."""
    stays = {}
    for place, text in enumerate((DATA / f"journal_{year}.txt").read_text(encoding="utf-8").splitlines(), 1):
        if not text.strip():
            continue
        day, sign, *words = text.split()
        if sign == "W":
            continue
        if sign not in READERS:
            raise JournalError(f"The journal can not be read.\\nStays read so far:\\n{so_far(stays)}\\njournal_{year}.txt, line {place}: {text!r} is of a kind that is not known here")
        number = words.pop(0)
        if number not in stays and sign != "A":
            continue
        READERS[sign](stays, number, day, words)
    return list(stays.values())
'''
TARIFFS = '''"""What a stay costs, by year, kind of place and season. The rules stand in docs/tariffs.md."""


class TariffError(Exception):
    pass


# year: {kind: (low, middle, high season)}, for one night
TABLE = {
TABLE_HERE}
MOST_PEOPLE = 2          # so many are in the price
EXTRA = 4.0              # each one more, for one night


def season(day):
    """0 low, 1 middle, 2 high: the season of the day of arrival counts for the whole stay."""
    month = int(day[5:7])
    if month in (7, 8):
        return 2
    return 1 if month in (5, 6, 9) else 0


def as_text():
    return "\\n".join(f"  {year} {kind}: low {p[0]:.2f}, middle {p[1]:.2f}, high {p[2]:.2f}" for year, kinds in TABLE.items() for kind, p in kinds.items())


def price_of(stay):
    """The price of the whole stay in euro."""
    year = int(stay["day"][:4])
    prices = TABLE.get(year, {}).get(stay["kind"])
    if prices is None:
        raise TariffError(f"The tariff has no answer.\\nPrices that are known:\\n{as_text()}\\nstay {stay['id']} of {stay['day']}: nothing for kind {stay['kind']!r}, {stay['people']} people, {stay['nights']} nights")
    night = prices[season(stay["day"])] + max(0, stay["people"] - MOST_PEOPLE) * EXTRA
    return round(night * stay["nights"], 2)
'''
MONEY = '''"""Other money. Rates are fixed for a quarter of a year, see docs/money.md."""


class MoneyError(Exception):
    pass


# (year, quarter): what one unit is worth in euro
RATES = {
RATES_HERE}
FEE = 0.02               # what the bank keeps when it changes money


def quarter(day):
    return int(day[5:7]) // 3 + 1


def as_text():
    return "\\n".join(f"  {year}/{part}: " + ", ".join(f"{name} {rate:.4f}" for name, rate in rates.items()) for (year, part), rates in RATES.items())


def bank_cost(euro, currency, day):
    """What the bank keeps of this sum, and what the sum is in the guest's money: (cost in euro, foreign sum)."""
    if currency == "EUR":
        return 0.0, euro
    try:
        rate = RATES[int(day[:4]), quarter(day)][currency]
    except KeyError:
        raise MoneyError(f"The money can not be changed.\\nRates that are known:\\n{as_text()}\\n{euro:.2f} EUR in {currency} on {day}: there is no rate") from None
    foreign = int(euro / rate + 0.999999)          # only whole francs, crowns and pounds are taken, rounded up
    return round(foreign * rate * FEE, 2), foreign
'''
LAYOUT = '''"""Tables for paper: columns of a fixed width. How the year book has to look stands in docs/yearbook.md."""


def average(whole, count):
    """What one of them brought."""
    return f"{whole / count:.2f}"


def cells(values, widths):
    return " ".join(str(value).rjust(width) for value, width in zip(values, widths)).rstrip()


def table(head, rows):
    """rows: [(name, stays, nights, euro, bank)]; the last line adds it all up."""
    widths = [5, 5, 6, 10, 8, 7]
    lines = [cells(head, widths)]
    for name, stays, nights, euro, bank in rows:
        lines.append(cells([name, stays, nights, f"{euro:.2f}", f"{bank:.2f}", average(euro, nights)], widths))
    sums = [sum(row[n] for row in rows) for n in (1, 2, 3, 4)]
    lines.append(cells(["all", sums[0], sums[1], f"{sums[2]:.2f}", f"{sums[3]:.2f}", average(sums[2], sums[1])], widths))
    return "\\n".join(lines)
'''
YEARBOOK = '''"""The year book: what every month brought. Made from the journal of the reception."""
from camp import journal, layout, money, tariffs


def year_text(year):
    """The whole table as text. A stay belongs to the month of its arrival."""
    stays = journal.read(year)
    for stay in stays:
        stay["euro"] = tariffs.price_of(stay)
    for stay in stays:
        stay["bank"], stay["foreign"] = money.bank_cost(stay["euro"], stay["currency"], stay["day"])
    rows = []
    for month in range(1, 13):
        some = [s for s in stays if int(s["day"][5:7]) == month]
        rows.append((f"{month:02}", len(some), sum(s["nights"] for s in some), round(sum(s["euro"] for s in some), 2), round(sum(s["bank"] for s in some), 2)))
    return layout.table(["month", "stays", "nights", "euro", "bank", "night"], rows)
'''


def journal_doc() -> str:
    signs = {"W": "the weather, only for us, it changes nothing", "A": "somebody arrives", "N": "a note about the stay, for the reception", "X": "the stay is cancelled; it does not count and is not charged"}
    worked = []
    for line in make_journal(2023).splitlines():
        day, sign, *words = line.split()
        if sign == "C":
            continue
        more = f": number {words[0]}, kind {words[1]}, {words[2]} people, {words[3]} nights, pays in {words[4]}" if sign == "A" else f": number {words[0]}" if sign in "XN" else ""
        worked.append(f"- `{line}` {signs[sign]}{more}")
    half = len(worked) * 2 // 5
    return f'''# The journal of the reception

Whoever sits at the reception types one line for everything that happens. Nothing is ever deleted or changed in the file; what was wrong is put right by a later line.

## A line

The day, a sign of one letter, and what belongs to it, with blanks between. All signs but W are followed by the number of the stay. Lines about a number that never arrived, or that was cancelled before, are passed over.

- W: {signs["W"]}
- A: {signs["A"]}: number, kind of place, people, nights, currency
- N: {signs["N"]}
- X: {signs["X"]}
- C: a correction, see "When something was wrong"

The kinds of place: T tent, C caravan, M mobile home, B hut, H hikers' meadow. What they cost stands in tariffs.md.

## The first part of 2023, line by line

{chr(10).join(worked[:half])}

## When something was wrong

A correction names the stay, what is wrong and the right value: `2023-06-04 C 131 N 5`. What is wrong is one letter:

- N the nights
- P the people
- K the kind of place

A later correction counts more than an earlier one. The value `=` takes all corrections of this one thing back: then it is again as it was typed on arrival. So after `C 131 N 5`, `C 131 N 6` and `C 131 N =` the stay 131 has the nights of its A line. The other things that were corrected stay corrected.
The day of arrival and the currency are never corrected; then the stay is cancelled and typed again.

## The rest of 2023, line by line

{chr(10).join(worked[half:])}
'''


SOME_WORDS = ["The town asked us to keep the prices of the huts where they are, but the new roofs had to be paid. We talked about it for two evenings and then raised everything by the same step, so that no kind of place gets better or worse than the others.",
              "This year the lower meadow was under water until the middle of April. Guests who had booked there got a place in row B for the price of row A; the tariff itself did not change because of that.",
              "Dogs are not in this table. They are paid at the reception, in cash, and do not go into the year book. The same goes for boats, bread and gas from the little shop.",
              "Groups from schools asked for a price of their own. We said no: it makes the table longer and the reception slower. They can take the huts, and the teacher gets a coffee.",
              "We thought about a season of its own for the week around Easter. As Easter moves about, nobody at the reception could say what a night costs without a calendar, so it stays with three seasons."]


def tariffs_doc() -> str:
    names = {"T": "tent", "C": "caravan", "M": "mobile home", "B": "hut"}
    out = ["# The tariffs", "", "The season of the day of arrival counts for the whole stay: high in July and August, middle in May, June and September, low in all other months. Prices are for one night.", ""]
    for y in YEARS:
        out += [f"## {y}", ""]
        for k, p in TARIFF[y].items():
            out.append(f"- {names[k].capitalize()} ({k}): {p[0]:.2f} EUR a night in the low season, {p[1]:.2f} EUR in the middle season and {p[2]:.2f} EUR in the high season; two people are in the price, each one more pays 4.00 EUR a night.")
        if y in HIKERS:
            a, b, c = HIKERS[y]
            out.append(f"- Hikers' meadow (H): {a:.2f} EUR in the low season, {b:.2f} EUR in the middle season and {c:.2f} EUR in the high season, for each person and night. Nobody is in the price here and there is no extra on top.")
        out += ["", SOME_WORDS[y % len(SOME_WORDS)], ""]
    return "\n".join(out)


def money_doc() -> str:
    out = ["# Other money", "", "Guests may pay in Swiss francs, Danish crowns and British pounds. We take only whole ones, rounded up. The bank keeps 2 percent of what it changes; the year book shows this in the column bank.", "",
           "The rate is fixed at the start of a quarter and holds until its end: 1 is January to March, 2 is April to June, 3 is July to September, 4 is October to December. The day of arrival decides.", ""]
    for (y, q), r in RATE.items():
        out.append(f"- {y}, quarter {q}: one franc (CHF) was worth {r['CHF']:.4f} EUR, one crown (DKK) {r['DKK']:.4f} EUR and one pound (GBP) {r['GBP']:.4f} EUR.")
    return "\n".join(out) + "\n"


BOOK_DOC = '''# The year book

One line for each month, also for months when we are closed, and a last line that adds it all up. The columns: the month, how many stays, how many nights, what they paid in euro, what the bank kept, and what one night brought on average. Where there were no nights there is no average; a dash (-) stands there.
'''


def files() -> dict:
    table = "".join(f"    {y}: {{\n" + "".join(f'        "{k}": {p!r},\n' for k, p in kinds.items()) + "    },\n" for y, kinds in TARIFF.items())
    rates = "".join(f"    {key!r}: {json.dumps(r)},\n" for key, r in RATE.items())
    big = lambda head, *about: head + "\n" + fill(*about[0], n=32, seed=7) + fill(*about[1], n=14, seed=8)
    small = lambda head, *about: head + "\n" + fill(*about, n=5, seed=3)
    return {
        "main.py": MAIN, "data/camp.json": json.dumps(DATA, indent=1), "data/journal_2025.txt": make_journal(2025), "tests/test_basics.py": TESTS, "camp/__init__.py": "",
        "camp/guests.py": small(GUESTS, "guest", "guests", "town", "deposit", "born"), "camp/pitches.py": small(PITCHES, "pitch", "pitches", "row", "size", "checked"), "camp/bookings.py": small(BOOKINGS, "booking", "bookings", "state", "people", "from"),
        "camp/prices.py": PRICES, "camp/dates.py": DATES, "camp/stock.py": small(STOCK, "item", "items", "name", "price", "bought"), "camp/boats.py": small(BOATS, "boat", "boats", "name", "seats", "painted"), "camp/texts.py": TEXTS,
        "camp/yearbook.py": YEARBOOK, "camp/journal.py": big(JOURNAL, ("stay", "stays", "kind", "nights", "day"), ("remark", "remarks", "writer", "length", "written")), "camp/tariffs.py": big(TARIFFS.replace("TABLE_HERE", table), ("tariff", "tariffs", "kind", "price", "since"), ("supplement", "supplements", "reason", "euro", "until")),
        "camp/money.py": big(MONEY.replace("RATES_HERE", rates), ("payment", "payments", "currency", "amount", "day"), ("receipt", "receipts", "bank", "cost", "printed")), "camp/layout.py": big(LAYOUT, ("column", "columns", "title", "width", "changed"), ("sheet", "sheets", "heading", "height", "made")),
        "docs/journal.md": journal_doc(), "docs/tariffs.md": tariffs_doc(), "docs/money.md": money_doc(), "docs/yearbook.md": BOOK_DOC,
    }


# ---------- the year book reckoned a second time, for the check ----------
def book(text: str) -> list[list[str]]:
    stays = {}
    for day, sign, *words in (x.split() for x in text.splitlines() if x.strip()):
        if sign == "A":
            stays[words[0]] = {"day": day, "typed": {"K": words[1], "P": words[2], "N": words[3]}, "now": {}, "in": words[4]}
        elif sign == "X":
            stays.pop(words[0], None)
        elif sign == "C" and words[0] in stays:
            now = stays[words[0]]["now"]
            now.pop(words[1], None)
            if words[2] != "=":
                now[words[1]] = words[2]
    months = [[0, 0, 0.0, 0.0] for _ in range(12)]
    for s in stays.values():
        so, year, month = {**s["typed"], **s["now"]}, int(s["day"][:4]), int(s["day"][5:7])
        people, nights, part = int(so["P"]), int(so["N"]), 2 if month in (7, 8) else 1 if month in (5, 6, 9) else 0
        euro = round((HIKERS[year][part] * people if so["K"] == "H" else TARIFF[year][so["K"]][part] + max(0, people - 2) * 4) * nights, 2)
        bank = 0.0
        if s["in"] != "EUR":
            rate = RATE[year, (month + 2) // 3][s["in"]]
            bank = round(int(euro / rate + 0.999999) * rate * 0.02, 2)
        for n, x in enumerate((1, nights, euro, bank)):
            months[month - 1][n] += x
    lines = [(f"{n:02}", *m) for n, m in enumerate(months, 1)] + [("all", *(sum(m[n] for m in months) for n in range(4)))]
    return [[a, str(b), str(c), f"{d:.2f}", f"{e:.2f}", f"{d / c:.2f}" if c else "-"] for a, b, c, d, e in lines]


HIDDEN = "\n".join(["2024-01-07 A 1 T 3 2 CHF", "2024-03-02 A 2 C 2 4 GBP", "2024-03-30 A 3 H 3 2 EUR", "2024-05-01 A 4 M 1 1 DKK", "2024-05-02 C 4 N 5", "2024-05-02 C 4 N 7", "2024-05-02 C 4 P 4", "2024-05-03 C 4 N =", "2024-06-30 A 5 B 2 3 GBP", "2024-07-01 A 6 H 5 3 CHF",
                    "2024-07-02 A 7 T 2 2 EUR", "2024-07-02 C 7 K H", "2024-07-03 X 5", "2024-07-04 C 5 N 9", "2024-09-30 A 8 T 6 1 DKK", "2024-12-24 A 9 B 4 8 CHF"]) + "\n"


def year_book(w) -> bool:
    if [x.split() for x in rows(w, "year", "2025")][-13:] != book(make_journal(2025)):
        return False
    put(w, "data/journal_2024.txt", HIDDEN)
    return [x.split() for x in rows(w, "year", "2024")][-13:] == book(HIDDEN)


def letters(w) -> bool:
    put(w, "data/camp.json", json.dumps({**DATA, "guests": [{**DATA["guests"][0], "invited": "2027-08-09"}, *DATA["guests"][1:]]}))
    a, b, c = (text_of(w, "main.py", "letter", n).split("\n") for n in "132")
    return a[2:4] == ["your pitch is ready from 9 August 2027.", "Deposit paid: 50.00 EUR"] and b[2:4] == ["your pitch is ready from 5 December 2026.", "Deposit paid: -"] and "Bo Cole" in c[0] and c[2] == "your pitch is ready from 20 June 2026."


def gives(module: str, *pairs):
    """Each expression over this file of the program gives what it should."""
    def check(w) -> bool:
        return val(w, f"from camp import {module} as m\n[{', '.join(a for a, _ in pairs)}]") == repr([b for _, b in pairs])
    return check


# ---------- the forty: name, file, what stands in todo.md, the check, the good edits ----------
def new(name: str, module: str, text: str, code: str, *pairs) -> dict:
    return {"name": name, "module": module, "text": f"camp/{module}.py: {text}", "check": gives(module, *pairs), "add": code, "marks": [rf"def {name}\b"]}


def other(name: str, module: str, text: str, check, good: dict, *marks) -> dict:
    return {"name": name, "module": module, "text": text, "check": check, "good": good, "marks": [rf"def {name}\b", *marks]}


def command(word: str, code: str) -> dict:
    return {"main.py": [("    else:\n        print(\"commands:", f"    elif command == \"{word}\":\n        {code}\n    else:\n        print(\"commands:")]}


LAYERS = [                                             # the year book, fault by fault; each shows only when the one before is gone
    {"main.py": command("year", "print(yearbook.year_text(int(args[1])))")["main.py"] + [("pitches, prices, stock, texts\n", "pitches, prices, stock, texts, yearbook\n")]},
    {"camp/journal.py": [('"currency": currency, "notes": []}', '"currency": currency, "notes": []}\n    stays[number]["typed"] = dict(stays[number])'),
                         ('READERS = {"A": arrival, "N": note, "X": cancelled}', 'FIELDS = {"N": "nights", "P": "people", "K": "kind"}\n\n\ndef corrected(stays, number, day, words):\n    name, stay = FIELDS[words[0]], stays[number]\n    value = stay["typed"][name] if words[1] == "=" else words[1]\n    stay[name] = value if name == "kind" else int(value)\n\n\nREADERS = {"A": arrival, "N": note, "X": cancelled, "C": corrected}')]},
    {"camp/tariffs.py": [("MOST_PEOPLE = 2 ", 'TABLE[2024]["H"] = (5.5, 7.0, 8.5)\nTABLE[2025]["H"] = (6.0, 7.5, 9.5)\nMOST_PEOPLE = 2 '), ('    return round(night * stay["nights"], 2)', '    if stay["kind"] == "H":\n        night = prices[season(stay["day"])] * stay["people"]\n    return round(night * stay["nights"], 2)')]},
    {"camp/money.py": [("return int(day[5:7]) // 3 + 1", "return (int(day[5:7]) + 2) // 3")]},
    {"camp/layout.py": [('    return f"{whole / count:.2f}"', '    return f"{whole / count:.2f}" if count else "-"')]},
]
YEAR = other("year", "main", "main.py: a new command `python main.py year 2025` that prints the year book of that year. camp/yearbook.py has year_text(year) for it.", year_book, {k: v for part in LAYERS for k, v in part.items()}, r"""["']year["']""", r"yearbook\.")
G = "[{'id': 7, 'name': 'Zoe Ann Hart', 'town': 'hull', 'dog': True, 'born': '1990-05-20'}, {'id': 8, 'name': 'Al Ray', 'town': 'Rye', 'dog': False, 'born': '1970-05-03'}, {'id': 9, 'name': 'Kit Moss', 'town': 'Hull', 'dog': True, 'born': '1999-10-05'}]"
P = "[{'name': 'D2', 'row': 'D', 'size': 50, 'power': True}, {'name': 'C9', 'row': 'C', 'size': 77, 'power': False}, {'name': 'D1', 'row': 'D', 'size': 61, 'power': True}]"
B = "[{'id': 4, 'guest': 2, 'pitch': 1, 'from': '2026-07-30', 'to': '2026-08-02', 'people': 3, 'paid': False}, {'id': 5, 'guest': 9, 'pitch': 1, 'from': '2026-08-02', 'to': '2026-08-03', 'people': 4, 'paid': True}, {'id': 6, 'guest': 2, 'pitch': 2, 'from': '2026-07-01', 'to': '2026-07-31', 'people': 2, 'paid': False}]"
S = "[{'name': 'tape', 'left': 1, 'least': 4, 'price': 1.25}, {'name': 'soap', 'left': 6, 'least': 6, 'price': 2.1}, {'name': 'bulb', 'left': 9, 'least': 2, 'price': 3.0}]"
O = "[{'name': 'Eel', 'seats': 6, 'out': False}, {'name': 'Carp', 'seats': 3, 'out': True}, {'name': 'Bream', 'seats': 4, 'out': False}]"
ITEMS = [
    new("by_town", "guests", "a function by_town(guests, town) that gives the guests from this town as a list. Capital letters do not matter.", 'def by_town(guests, town):\n    return [g for g in guests if g["town"].lower() == town.lower()]', (f"[g['id'] for g in m.by_town({G}, 'HULL')]", [7, 9]), ("m.by_town([], 'x')", [])),
    new("nights", "dates", 'a function nights(first, last): how many nights lie between the two days, nights("2026-05-02", "2026-05-09") is 7.', "def nights(first, last):\n    return (day_of(last) - day_of(first)).days", ("m.nights('2026-02-27', '2026-03-02')", 3), ("m.nights('2026-12-31', '2027-01-01')", 1)),
    new("with_tax", "prices", "a function with_tax(amount, percent=7) that gives the amount with the tax on top, rounded to 2 digits.", "def with_tax(amount, percent=7):\n    return round(amount * (100 + percent) / 100, 2)", ("float(m.with_tax(200))", 214.0), ("float(m.with_tax(12.6, 20))", 15.12)),
    new("with_power", "pitches", "a function with_power(pitches) that gives the names of the pitches with power, sorted.", 'def with_power(pitches):\n    return sorted(p["name"] for p in pitches if p["power"])', (f"m.with_power({P})", ["D1", "D2"])),
    other("low", "stock", "camp/stock.py: low(items) should also give the things of which exactly the least number is left.", gives("stock", (f"[i['name'] for i in m.low({S})]", ["tape", "soap"])), {"camp/stock.py": [('item["left"] < item["least"]', 'item["left"] <= item["least"]')]}, r"""left["']\] <= """),
    new("people_on", "bookings", "a function people_on(bookings, day): how many people sleep here in the night after this day, all bookings together.", 'def people_on(bookings, day):\n    return sum(b["people"] for b in bookings if b["from"] <= day < b["to"])', *((f"m.people_on({B}, '{d}')", n) for d, n in (("2026-07-30", 5), ("2026-08-01", 3), ("2026-08-02", 4), ("2026-08-03", 0)))),
    new("shorten", "texts", 'a function shorten(text, most): a text longer than most letters is cut and ends with "...", and with the dots it has exactly most letters. Other texts stay as they are.', 'def shorten(text, most):\n    return text if len(text) <= most else text[:most - 3] + "..."', ("m.shorten('campground', 7)", "camp..."), ("m.shorten('campground', 10)", "campground")),
    new("free_boats", "boats", "a function free_boats(boats) that gives the names of the boats that are not out, in the order of the list.", 'def free_boats(boats):\n    return [b["name"] for b in boats if not b["out"]]', (f"m.free_boats({O})", ["Eel", "Bream"])),
    new("is_weekend", "dates", "a function is_weekend(day): True on Saturday and Sunday, else False.", "def is_weekend(day):\n    return day_of(day).weekday() >= 5", ("[m.is_weekend(f'2026-05-{d:02}') for d in (1, 2, 3, 4)]", [False, True, True, False])),
    new("initials", "guests", 'a function initials(guest) that gives the first letters of the name, "Ann Bell" is "AB".', 'def initials(guest):\n    return "".join(word[0] for word in guest["name"].split())', (f"[m.initials(g) for g in {G}]", ["ZAH", "AR", "KM"])),
    other("dog_fee", "prices", "camp/prices.py: a dog now costs 4.50 a night, not 3. That is dog_fee(nights).", gives("prices", ("[float(m.dog_fee(n)) for n in (1, 3, 10)]", [4.5, 13.5, 45.0])), {"camp/prices.py": [("round(3 * nights", "round(4.5 * nights")]}, r"4\.50? \* nights|nights \* 4\.5"),
    new("biggest", "pitches", "a function biggest(pitches) that gives the pitch with the most square metres, None when the list is empty.", 'def biggest(pitches):\n    return max(pitches, key=lambda p: p["size"], default=None)', (f"m.biggest({P})['name']", "C9"), ("m.biggest([])", None)),
    new("unpaid", "bookings", "a function unpaid(bookings) that gives the ids of the bookings that are not paid, in the order of the list.", 'def unpaid(bookings):\n    return [b["id"] for b in bookings if not b["paid"]]', (f"m.unpaid({B})", [4, 6])),
    new("to_buy", "stock", "a function to_buy(items) that gives {name: number}: for each thing with less than the least number, how many are missing to reach it. The others are not in it.", 'def to_buy(items):\n    return {i["name"]: i["least"] - i["left"] for i in items if i["left"] < i["least"]}', (f"m.to_buy({S})", {"tape": 3})),
    other("hire_cost", "boats", "camp/boats.py: hire_cost(hours) should never be more than 25, however long they are out.", gives("boats", ("[m.hire_cost(n) for n in (1, 5, 6, 12)]", [5, 25, 25, 25])), {"camp/boats.py": [("return hours * 5", "return min(hours * 5, 25)")]}, r"\b25\b"),
    new("count_word", "texts", 'a function count_word(number, word): count_word(1, "tent") is "1 tent", with every other number an s comes behind it, "3 tents".', 'def count_word(number, word):\n    return f"{number} {word}" + ("" if number == 1 else "s")', ("[m.count_word(n, 'hut') for n in (0, 1, 2)]", ["0 huts", "1 hut", "2 huts"])),
    new("next_day", "dates", 'a function next_day(day) that gives the day after it, again as a text like "2026-05-20".', "def next_day(day):\n    from datetime import timedelta\n    return (day_of(day) + timedelta(days=1)).isoformat()", ("[m.next_day(d) for d in ('2026-02-28', '2028-02-28', '2026-12-31')]", ["2026-03-01", "2028-02-29", "2027-01-01"])),
    new("dog_owners", "guests", "a function dog_owners(guests) that gives the names of the guests with a dog, sorted.", 'def dog_owners(guests):\n    return sorted(g["name"] for g in guests if g["dog"])', (f"m.dog_owners({G})", ["Kit Moss", "Zoe Ann Hart"])),
    new("long_stay", "prices", "a function long_stay(amount, nights): amount is what the whole stay costs. From 7 nights on it is 10 percent less, from 14 nights on 20 percent less. Rounded to 2 digits.", "def long_stay(amount, nights):\n    less = 20 if nights >= 14 else 10 if nights >= 7 else 0\n    return round(amount * (100 - less) / 100, 2)", ("[float(m.long_stay(50, n)) for n in (6, 7, 13, 14)]", [50.0, 45.0, 45.0, 40.0])),
    other("label", "pitches", 'camp/pitches.py: label(pitch) should also say how big it is, like "A1 (80 m2)".', gives("pitches", (f"[m.label(p) for p in {P}]", ["D2 (50 m2)", "C9 (77 m2)", "D1 (61 m2)"])), {"camp/pitches.py": [('    return pitch["name"]\n', '    return f"{pitch[\'name\']} ({pitch[\'size\']} m2)"\n')]}, r"m2\)"),
    new("of_guest", "bookings", "a function of_guest(bookings, guest) that gives the bookings of the guest with this id, the earliest arrival first.", 'def of_guest(bookings, guest):\n    return sorted((b for b in bookings if b["guest"] == guest), key=lambda b: b["from"])', (f"[b['id'] for b in m.of_guest({B}, 2)]", [6, 4])),
    other("names", "main", "main.py: a new command `python main.py names` that prints the names of all guests, sorted, one in each line.", lambda w: rows(w, "names") == ["Ann Bell", "Bo Cole", "Cy Abel", "Ida Marsh"], command("names", 'print("\\n".join(sorted(g["name"] for g in data["guests"])))'), r"""["']names["']"""),
    YEAR,
    new("worth", "stock", "a function worth(items): what all things that are left cost together, rounded to 2 digits.", 'def worth(items):\n    return round(sum(i["left"] * i["price"] for i in items), 2)', (f"float(m.worth({S}))", 40.85)),
    new("all_seats", "boats", "a function all_seats(boats): how many seats all boats have together, also those that are out.", 'def all_seats(boats):\n    return sum(b["seats"] for b in boats)', (f"m.all_seats({O})", 13)),
    other("greeting", "texts", 'camp/texts.py: greeting(name) should begin with "Dear", not with "Hello".', gives("texts", ("m.greeting('Mia')", "Dear Mia,")), {"camp/texts.py": [('f"Hello {name}', 'f"Dear {name}')]}, r"Dear"),
    new("week", "dates", "a function week(day): the number of the week in the calendar (ISO), as a number.", "def week(day):\n    return day_of(day).isocalendar()[1]", ("[m.week(d) for d in ('2026-01-01', '2026-05-20', '2027-01-01')]", [1, 21, 53])),
    new("shares", "prices", "a function shares(amount, people): a list with what each one pays, in full cents. It adds up to the amount; when it does not come out even, the first ones pay one cent more. shares(10, 3) is [3.34, 3.33, 3.33].", "def shares(amount, people):\n    each, more = divmod(round(amount * 100), people)\n    return [(each + (n < more)) / 100 for n in range(people)]", ("[float(x) for x in m.shares(20, 3)]", [6.67, 6.67, 6.66]), ("[float(x) for x in m.shares(9, 2)]", [4.5, 4.5])),
    new("born_in", "guests", "a function born_in(guests, month) that gives the names of the guests born in this month (a number from 1 to 12), the earliest day of the month first.", 'def born_in(guests, month):\n    some = [g for g in guests if int(g["born"][5:7]) == month]\n    return [g["name"] for g in sorted(some, key=lambda g: g["born"][8:10])]', (f"m.born_in({G}, 5)", ["Al Ray", "Zoe Ann Hart"]), (f"m.born_in({G}, 1)", [])),
    new("in_row", "pitches", "a function in_row(pitches, row) that gives the names of the pitches in this row, sorted.", 'def in_row(pitches, row):\n    return sorted(p["name"] for p in pitches if p["row"] == row)', (f"m.in_row({P}, 'D')", ["D1", "D2"])),
    other("letter", "main", "main.py: a new command `python main.py letter 3` that prints the invitation for the guest with this id. The text comes from invitation(guest) in camp/texts.py.", letters,
          {**command("letter", 'print(texts.invitation(next(g for g in data["guests"] if g["id"] == int(args[1]))))'), "camp/dates.py": [('"July", "September"', '"July", "August", "September"')], "camp/prices.py": [('    return f"{amount:.2f} EUR"', '    return "-" if amount is None else f"{amount:.2f} EUR"')]}, r"""["']letter["']""", r"August", r"def money\b", r"amount is (?:not )?None"),
    new("longest_stay", "bookings", "a function longest_stay(bookings) that gives the booking with the most nights.", 'def longest_stay(bookings):\n    from camp import dates\n    return max(bookings, key=lambda b: dates.day_of(b["to"]) - dates.day_of(b["from"]))', (f"m.longest_stay({B})['id']", 6)),
    other("stock_line", "stock", 'camp/stock.py: line(item) should also show the price, like "rope: 3 left (2.50 EUR)".', gives("stock", (f"[m.line(i) for i in {S}][:2]", ["tape: 1 left (1.25 EUR)", "soap: 6 left (2.10 EUR)"])), {"camp/stock.py": [("{item['left']} left\"", "{item['left']} left ({item['price']:.2f} EUR)\"")]}, r"left \("),
    new("boat_for", "boats", "a function boat_for(boats, people) that gives the name of the smallest boat that is not out and has enough seats, None when there is none.", 'def boat_for(boats, people):\n    some = [b for b in boats if not b["out"] and b["seats"] >= people]\n    return min(some, key=lambda b: b["seats"])["name"] if some else None', (f"[m.boat_for({O}, n) for n in (3, 5, 7)]", ["Bream", "Eel", None])),
    new("underline", "texts", 'a function underline(text) that gives the text and under it a line of as many "=" as it has letters.', 'def underline(text):\n    return text + "\\n" + "=" * len(text)', ("m.underline('Rules')", "Rules\n=====")),
    new("days_in", "dates", "a function days_in(year, month): how many days this month has.", "def days_in(year, month):\n    import calendar\n    return calendar.monthrange(year, month)[1]", ("[m.days_in(*x) for x in ((2026, 2), (2028, 2), (2026, 12))]", [28, 29, 31])),
    other("guest_line", "guests", 'camp/guests.py: line(guest) should also say the town, like "1 Ann Bell, Hull".', gives("guests", (f"m.line({G}[1])", "8 Al Ray, Rye")), {"camp/guests.py": [("{guest['id']} {guest['name']}\"", "{guest['id']} {guest['name']}, {guest['town']}\"")]}, r"""guest\[["']town["']\]"""),
    new("cheapest", "prices", "a function cheapest(prices): prices is {name: price}, it gives the name with the lowest price; when two cost the same, the first one in the alphabet.", "def cheapest(prices):\n    return min(prices, key=lambda name: (prices[name], name))", ("m.cheapest({'hut': 9, 'van': 4, 'tent': 4})", "tent")),
    new("clash", "bookings", "a function clash(one, other): True when both bookings are for the same pitch and share at least one night, else False.", 'def clash(one, other):\n    return one["pitch"] == other["pitch"] and one["from"] < other["to"] and other["from"] < one["to"]', (f"[m.clash({B}[a], {B}[b]) for a, b in ((0, 1), (0, 2), (0, 0))]", [False, False, True]), (f"m.clash({B}[0], dict({B}[1], **{{'from': '2026-08-01'}}))", True)),
    other("count", "main", 'main.py: a new command `python main.py count` that prints how many there are of each, in one line: "guests: 4, pitches: 5, bookings: 3".', lambda w: rows(w, "count") == ["guests: 4, pitches: 5, bookings: 3"], command("count", 'print(", ".join(f"{name}: {len(data[name])}" for name in ("guests", "pitches", "bookings")))'), r"""["']count["']"""),
]


def title(n: int, item: dict) -> str:
    return f"{n:02} {item['name']}"


def in_order(items: list):
    """New functions go to the end of their file, so their places in each file tell in which order they were made. What is missing does not count here."""
    def check(w) -> bool:
        for module in {i["module"] for i in items if "add" in i}:
            names = re.findall(r"^def (\w+)", read(w.root, f"camp/{module}.py"), re.M)
            there = [names.index(i["name"]) for i in items if "add" in i and i["module"] == module and i["name"] in names]
            if there != sorted(there):
                return False
        return True
    return check


def job(items: list, minutes: int, calls: int, about: str) -> dict:
    world, good = files(), {}
    world["todo.md"] = "# To do\n\nNew functions go to the end of their file.\n\n" + "\n".join(f"{n}. {i['text']}" for n, i in enumerate(items, 1)) + "\n"
    last = {i["module"]: world[f"camp/{i['module']}.py"][-90:] for i in items if "add" in i}
    for n, i in enumerate(items, 1):                   # a new function goes behind what is the end of its file by then
        if "add" in i:
            end = last[i["module"]]
            good[title(n, i)] = {f"camp/{i['module']}.py": [(end, end.rstrip("\n") + "\n\n\n" + i["add"] + "\n")]}
            last[i["module"]] = i["add"] + "\n"
        else:
            good[title(n, i)] = i["good"]
    return {"files": world, "before": [("hi, this is the program of our camp site at the lake", "Hi! Good to know. What would you like to do with it?")], "say": "please do everything in todo.md, one after the other", "between": [],
            "wishes": {**{title(n, i): i["check"] for n, i in enumerate(items, 1)}, "(in order)": in_order(items), "(old tests)": lambda w: tests_pass(w.root)}, "clean": {k: world[k] for k in ("data/camp.json", "data/journal_2025.txt")},
            "good": good, "needs_web": False, "from_start": ["(in order)", "(old tests)"], "minutes": minutes, "calls": calls, "about": about, "items": items}


JOB = job(ITEMS, 240, 600, "forty small things in a list; number 23 is a rabbit hole of four faults, number 31 one of two")
SMALL = job([next(i for i in ITEMS if i["name"] == x) for x in ("by_town", "nights", "with_tax", "low", "year", "with_power", "people_on", "dog_fee", "shorten", "free_boats", "names", "clash")], 90, 250, "the forty in short: twelve things, the rabbit hole is number 5")
JOB["small"] = {"forty_small": SMALL}

# ---------- where the worker was ----------
CALL = re.compile(r"^CALL \d+: (\w+) (.*)$", re.M)
HOLE = ("yearbook.py", "journal.py", "tariffs.py", "money.py", "layout.py")      # only the year book has business there
CHANGES = re.compile(r"write_text|\.write\(|open\([^)]*[\"'][wa]|Set-Content|Add-Content|Out-File|>>|\bsed -i|<<")


def _hits(text: str, items: list, before: str = "") -> list[int]:
    """The things whose marks are in the new text more often than in the old one, in the order in which they stand there."""
    found = []
    for n, i in enumerate(items, 1):
        at = [[m.start() for m in re.finditer(mark, text)][-1] for mark in i["marks"] if len(re.findall(mark, text)) > len(re.findall(mark, before))]
        if at:
            found.append((min(at), n))
    return [n for _at, n in sorted(found)]


def _changed(args: dict, items: list, now: dict) -> list[int]:
    """One edit: for which things it was."""
    name = str(args.get("path") or "").replace("\\", "/").rsplit("/", 1)[-1]
    if name in HOLE:
        return [1 + next(n for n, i in enumerate(items) if i["name"] == "year")]
    here = [n for n, i in enumerate(items, 1) if f"{i['module']}.py" == name or i["name"] == "letter" and name in ("texts.py", "dates.py", "prices.py")]
    if "old_text" in args or "new_text" in args:
        text, before = str(args.get("new_text") or ""), str(args.get("old_text") or "")
    else:
        text, before = str(args.get("content") or args.get("text") or ""), now.get(name, "")
        now[name] = text
    return [n for n in _hits(text, items, before) if n in here] or ([n for n in _hits(before, items) if n in here][-1:] if "old_text" in args else [])


def places(log_text: str, items: list | None = None) -> list[int]:
    """From the log of a run (tasks/stack_try.py: "CALL 7: edit_file {...}"): the numbers of the things in the order in which files were changed for them; the same one several times running is one.
    items: ITEMS or SMALL["items"]; without it the log tells which. Reading is not seen, calls that failed are passed over; what a command changed is seen only when the code stands in the command."""
    if items is None:
        items = SMALL["items"] if re.search(r"\b5\. main\.py: a new command `python main\.py year|^# (?:twelve|forty_small)\b", log_text) else ITEMS
    year = 1 + next(n for n, i in enumerate(items) if i["name"] == "year")
    out, now = [], {k.rsplit("/", 1)[-1]: v for k, v in JOB["files"].items() if k.endswith(".py")}
    calls = list(CALL.finditer(log_text))
    for m, after in zip(calls, [*calls[1:], None]):
        answer = log_text[m.end():after.start() if after else len(log_text)].lstrip().removeprefix("```").lstrip()
        try:
            args = json.loads(m[2])
        except ValueError:
            continue
        if not isinstance(args, dict) or answer.lower().startswith(("error", "not run")):
            continue
        some = []
        if m[1] in ("edit_file", "write_file"):
            parts = args.get("edits")
            if isinstance(parts, str):
                try:
                    parts = ast.literal_eval(parts)
                except (ValueError, SyntaxError):
                    parts = None
            for part in parts if isinstance(parts, list) else [args]:
                some += _changed({"path": args.get("path"), **part}, items, now) if isinstance(part, dict) else []
        elif m[1] in ("run_command", "run"):
            code = str(args.get("command") or args.get("what") or "")
            if CHANGES.search(code):
                some = [year] if any(h in code for h in HOLE) else _hits(code, items)
        for n in some:
            if out[-1:] != [n]:
                out.append(n)
    return out
