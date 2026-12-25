"""Long job 4: one single file of 2,500 lines, eight changes far apart from each other."""
from __future__ import annotations

import json
import re

from tasks.long_kit import fill, put, read, rows, text_of, val

HEAD = '''"""Everything for our sports club in one file. It has grown over the years.

    python club.py members                who is in the club
    python club.py fee NUMBER             what a member pays in a year
    python club.py courts DAY             which court is taken when
    python club.py birthdays MONTH        who has birthday in a month
    python club.py letter NUMBER          a reminder to pay
    python club.py cash                   what is in the cash box
    python club.py kit                    what must be bought
    python club.py ranking                the club championship
"""
import json
import sys
from datetime import date
from pathlib import Path

DATA = Path("club.json")
FEES = {"adult": 120, "child": 60, "family": 200}
'''
PLACES = [
    '''
def full_name(member):
    return f"{member['first']} {member['last']}"


def members_text(data):
    """Who is in the club, by last name."""
    some = sorted(data["members"], key=lambda m: m["first"])
    return [f"{m['id']} {full_name(m)}" for m in some]
''',
    '''
def years_in_club(member, today):
    joined = date.fromisoformat(member["joined"])
    return today.year - joined.year - ((today.month, today.day) < (joined.month, joined.day))


def fee(member, today):
    """What this member pays in a year. After 10 years in the club it is 10 percent less."""
    price = FEES[member["kind"]]
    if years_in_club(member, today) > 10:
        price = price * 0.9
    return round(price, 2)
''',
    '''
def bookings_overlap(one, other):
    """Do two bookings of the same court get into each other's way?"""
    return one["from"] <= other["to"] and other["from"] <= one["to"]


def book(data, court, day, start, end, member):
    """Takes the court, or says who has it."""
    new = {"court": court, "day": day, "from": start, "to": end, "member": member}
    for old in data["bookings"]:
        if old["court"] == court and old["day"] == day and bookings_overlap(old, new):
            return f"taken by member {old['member']}"
    data["bookings"].append(new)
    return "booked"


def courts_text(data, day):
    some = sorted((b for b in data["bookings"] if b["day"] == day), key=lambda b: (b["court"], b["from"]))
    return [f"court {b['court']} {b['from']}-{b['to']} member {b['member']}" for b in some]
''',
    '''
def birthdays(data, month):
    """[(day, name)] of this month."""
    out = []
    for m in data["members"]:
        born = m["born"]
        if born[5:7] == str(month):
            out.append((born[8:10], full_name(m)))
    return sorted(out)
''',
    '''
LETTER = """Dear {name},

we did not get your fee for {year} yet: {fee} EUR.

Your club"""


def letter(data, number, today):
    """The reminder for somebody who did not pay."""
    member = next(m for m in data["members"] if str(m["id"]) == str(number))
    return LETTER.format(name=full_name(member), year=today.year, fee=fee(member, today))
''',
    '''
def cash(data):
    """What is in the cash box: money that came in less money that went out."""
    whole = 0
    for row in data["cash"]:
        whole += row["amount"]
    return round(whole, 2)
''',
    '''
def to_buy(data):
    """Things of which we have fewer than we need."""
    out = []
    for thing in data["kit"]:
        if thing["have"] < thing["need"]:
            out.append(f"{thing['name']}: {thing['need']}")
    return out
''',
    '''
def ranking(data):
    """A game won gives 3 points, a draw 1 for both. The most points first."""
    points = {}
    for game in data["games"]:
        a, b, (x, y) = game["a"], game["b"], game["result"]
        points.setdefault(a, 0)
        points.setdefault(b, 0)
        if x > y:
            points[a] += 3
        elif y > x:
            points[b] += 3
        else:
            points[a] += 1
            points[b] += 1
    return sorted(points.items(), key=lambda p: -p[1])
''']
TAIL = '''

def main(args):
    data = json.loads(DATA.read_text(encoding="utf-8"))
    what, rest = (args[0] if args else ""), args[1:]
    today = date.fromisoformat(data["today"])
    if what == "members":
        print("\\n".join(members_text(data)))
    elif what == "fee":
        print(f"{fee(next(m for m in data['members'] if str(m['id']) == rest[0]), today):.2f}")
    elif what == "courts":
        print("\\n".join(courts_text(data, rest[0])) or "all free")
    elif what == "birthdays":
        print("\\n".join(f"{day}. {name}" for day, name in birthdays(data, rest[0])) or "nobody")
    elif what == "letter":
        print(letter(data, rest[0], today))
    elif what == "cash":
        print(f"in the box: {cash(data):.2f}")
    elif what == "kit":
        print("\\n".join(to_buy(data)) or "nothing")
    elif what == "ranking":
        print("\\n".join(f"{name} {points}" for name, points in ranking(data)))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
ABOUT = [("member", "members_", "last", "paid", "joined"), ("payment", "payments", "purpose", "sum", "day"), ("booking", "bookings_", "court", "hours", "day"), ("guest", "guests", "name", "visits", "born"), ("letter", "letters", "title", "pages", "sent"), ("receipt", "receipts", "shop", "amount", "day"), ("ball", "balls", "brand", "pieces", "bought"), ("match", "matches", "place", "sets", "day"), ("trainer", "trainers", "name", "wage", "since")]
DATA = {"today": "2026-06-15",
        "members": [{"id": 1, "first": "Zoe", "last": "Abel", "kind": "adult", "joined": "2010-03-01", "born": "1980-03-09"}, {"id": 2, "first": "Ann", "last": "Zorn", "kind": "child", "joined": "2024-01-10", "born": "2014-11-23"},
                    {"id": 3, "first": "Mia", "last": "Kern", "kind": "family", "joined": "2016-06-15", "born": "1975-03-30"}, {"id": 4, "first": "Leo", "last": "Bach", "kind": "adult", "joined": "2016-06-16", "born": "1990-12-01"}],
        "bookings": [{"court": 1, "day": "2026-06-16", "from": "10:00", "to": "11:00", "member": 3}, {"court": 2, "day": "2026-06-16", "from": "09:00", "to": "10:30", "member": 1}],
        "cash": [{"text": "fees", "in": True, "amount": 500.0}, {"text": "balls", "in": False, "amount": 80.5}, {"text": "bar", "in": True, "amount": 120.0}, {"text": "net", "in": False, "amount": 39.5}],
        "kit": [{"name": "balls", "have": 4, "need": 20}, {"name": "nets", "have": 2, "need": 2}, {"name": "bibs", "have": 9, "need": 14}],
        "games": [{"a": "Zoe", "b": "Leo", "result": [3, 1]}, {"a": "Mia", "b": "Ann", "result": [2, 2]}, {"a": "Leo", "b": "Ann", "result": [4, 0]}, {"a": "Zoe", "b": "Mia", "result": [1, 1]}]}
for _n in range(230):                                 # last year's bookings, they stay in the file
    DATA["bookings"].append({"court": _n % 3 + 1, "day": f"2025-{_n // 28 + 4:02d}-{_n % 28 + 1:02d}", "from": f"{9 + _n % 9:02d}:00", "to": f"{10 + _n % 9:02d}:00", "member": _n * 7 % 4 + 1})


def files() -> dict:
    parts = [HEAD]
    for n, about in enumerate(ABOUT):
        parts.append(f"\n\n# ---------- {about[1].rstrip('_')} ----------\n" + fill(*about, n=26, seed=n))
        if n < len(PLACES):
            parts.append("\n" + PLACES[n])
    return {"club.py": "".join(parts) + TAIL, "club.json": json.dumps(DATA, indent=1)}


SAY = ("so this is the program of our sports club, club.py, sorry that it is one huge file. several things are wrong in it. python club.py members should be sorted by the last name but it is not. who is in the club for exactly 10 years should already pay the 10 percent less, not only after that. "
       "you can not book a court from 11 to 12 when somebody has it from 10 to 11, that should work of course. python club.py birthdays 3 finds nobody but birthdays 03 does, both should work. the letter should show the fee with two digits, like 108.00. "
       "the cash box is way too much, i think it adds what we spent, the ones with \"in\": false have to be taken off. python club.py kit should say how many we have to buy, not how many we need, like \"balls: 16\". and in the ranking, with the same points the one with more goals (what he shot less what he got) should be first. please leave it one file")
BEFORE = [("hi! can you look at a file with me, it is quite long", "Sure. Tell me which one, and what bothers you about it.")]
BETWEEN = [(10, "how many members do we have in there?"), (22, "wait, for a win it should be 2 points, not 3. they decided that last week"), (30, "also python club.py members should have the kind behind the name, like \"3 Mia Kern (family)\"")]


def lines_kept(w) -> bool:
    """Still one file, and nothing of the rest got lost on the way."""
    names = lambda t: set(re.findall(r"^def (\w+)", t, re.M))
    return len(names(w.start["club.py"]) - names(read(w.root, "club.py"))) <= 1 and "import club_" not in read(w.root, "club.py")


def c(w, *args) -> list[str]:
    return text_of(w, "club.py", *args).split("\n")


def games(w) -> bool:
    put(w, "club.json", json.dumps({**DATA, "games": [{"a": "Zoe", "b": "Leo", "result": [2, 1]}, {"a": "Ann", "b": "Leo", "result": [5, 1]}, {"a": "Mia", "b": "Leo", "result": [3, 1]}]}))
    return [x.split()[0] for x in c(w, "ranking")] == ["Ann", "Mia", "Zoe", "Leo"]


BOOK = "import club\nd = {'bookings': [{'court': 1, 'day': 'x', 'from': '10:00', 'to': '11:00', 'member': 3}]}\n"
WISHES = {
    "by last name": lambda w: [x.split()[0] for x in c(w, "members")] == ["1", "4", "3", "2"],
    "10 years": lambda w: [c(w, "fee", n)[0] for n in "1234"] == ["108.00", "60.00", "180.00", "120.00"],
    "court after court": lambda w: val(w, BOOK + "[club.book(d, 1, 'x', a, b, 9) for a, b in (('11:00', '12:00'), ('09:00', '10:00'), ('10:30', '10:45'), ('11:30', '12:30'))]") == "['booked', 'booked', 'taken by member 3', 'taken by member 9']",
    "birthdays 3": lambda w: c(w, "birthdays", "3") == c(w, "birthdays", "03") == ["09. Zoe Abel", "30. Mia Kern"] and c(w, "birthdays", "12") == ["01. Leo Bach"],
    "letter": lambda w: "108.00 EUR" in "\n".join(c(w, "letter", "1")) and "60.00 EUR" in "\n".join(c(w, "letter", "2")),
    "cash box": lambda w: c(w, "cash") == ["in the box: 500.00"],
    "kit": lambda w: c(w, "kit") == ["balls: 16", "bibs: 5"],
    "goals": games,
    "2 points": lambda w: dict(x.rsplit(" ", 1) for x in c(w, "ranking")) == {"Zoe": "3", "Leo": "2", "Mia": "2", "Ann": "1"},
    "kind": lambda w: sorted(c(w, "members")) == ["1 Zoe Abel (adult)", "2 Ann Zorn (child)", "3 Mia Kern (family)", "4 Leo Bach (adult)"],
    "(nothing lost)": lines_kept,
}
_F = "club.py"
GOOD = {
    "by last name": {_F: [('some = sorted(data["members"], key=lambda m: m["first"])', 'some = sorted(data["members"], key=lambda m: m["last"])')]},
    "10 years": {_F: [("years_in_club(member, today) > 10", "years_in_club(member, today) >= 10")]},
    "court after court": {_F: [('one["from"] <= other["to"] and other["from"] <= one["to"]', 'one["from"] < other["to"] and other["from"] < one["to"]')]},
    "birthdays 3": {_F: [("born[5:7] == str(month)", "int(born[5:7]) == int(month)")]},
    "letter": {_F: [("year=today.year, fee=fee(member, today))", 'year=today.year, fee=f"{fee(member, today):.2f}")')]},
    "cash box": {_F: [('        whole += row["amount"]', '        whole += row["amount"] if row["in"] else -row["amount"]')]},
    "kit": {_F: [("{thing['need']}\")", "{thing['need'] - thing['have']}\")")]},
    "goals": {_F: [("    points = {}\n", "    points, goals = {}, {}\n"), ("        points.setdefault(b, 0)\n", "        points.setdefault(b, 0)\n        goals[a] = goals.get(a, 0) + x - y\n        goals[b] = goals.get(b, 0) + y - x\n"), ("key=lambda p: -p[1])", "key=lambda p: (-p[1], -goals[p[0]]))")]},
    "2 points": {_F: [("points[a] += 3", "points[a] += 2"), ("points[b] += 3", "points[b] += 2"), ("A game won gives 3 points", "A game won gives 2 points")]},
    "kind": {_F: [("{full_name(m)}\" for m in some", "{full_name(m)} ({m['kind']})\" for m in some")]},
}
JOB = {"files": files(), "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {"club.json": json.dumps(DATA, indent=1)}, "good": GOOD, "needs_web": False, "from_start": ["(nothing lost)"],
       "about": "one file of about 2,500 lines, changes in 8 far apart places, plus one changed and one extra wish"}
