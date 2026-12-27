"""Long job 8: it comes in the middle of a chat about a journey; two questions that have nothing to do with it are thrown in, and halfway he wants something the other way round. Trap: a child that counts half breaks who owes whom."""
from __future__ import annotations

import json
import random
import re

from tasks.long_kit import fill, put, read, rows, tests_ok, val

MAIN = '''"""What we spend on our journeys.

    python main.py list                  everything that was paid
    python main.py sum                   how much it was, in euros
    python main.py people                what each of us paid, and what each should have paid
    python main.py settle                who has to give money to whom
    python main.py budget                how much of the budget is gone
    python main.py packing               what must go into which bag
"""
import sys

from trips import budget, costs, packing, settle, share, storage


def main(args):
    trip = storage.load()
    what = args[0] if args else ""
    if what == "list":
        print("\\n".join(costs.line(c) for c in costs.in_order(trip["costs"])))
    elif what == "sum":
        print(f"{costs.whole(trip['costs']):.2f} EUR")
    elif what == "people":
        paid, due = share.paid(trip), share.due(trip)
        print("\\n".join(f"{name}: paid {paid[name]:.2f}, should {due[name]:.2f}" for name in trip["people"]))
    elif what == "settle":
        print("\\n".join(settle.lines(trip)) or "nobody owes anything")
    elif what == "budget":
        print(budget.text(trip))
    elif what == "packing":
        print("\\n".join(packing.lines(trip["packing"])))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
CORE = {
    "storage": '''"""Reads and writes trip.json."""
import json
from pathlib import Path

FILE = Path("trip.json")


def load():
    return json.loads(FILE.read_text(encoding="utf-8"))


def save(trip):
    FILE.write_text(json.dumps(trip, ensure_ascii=False, indent=1), encoding="utf-8")
''',
    "money": '''"""Other countries, other money."""
RATES = {"EUR": 1.0, "GBP": 0.80, "CHF": 0.95, "MAD": 10.80}      # so much of it is one euro


def in_euros(amount, currency="EUR"):
    return round(amount * RATES[currency], 2)
''',
    "costs": '''"""What was paid: {"day", "name", "text", "amount", "currency"}"""
from trips import money


def euros(cost):
    return money.in_euros(cost["amount"], cost.get("currency", "EUR"))


def in_order(costs):
    return sorted(costs, key=lambda c: c["day"])


def line(cost):
    """One line of the list."""
    return f"{cost['text']} {euros(cost):.2f} EUR, {cost['name']}, {cost['day']}"


def whole(costs):
    return round(sum(euros(c) for c in costs), 2)
''',
    "share": '''"""Who should pay how much. Everybody the same."""
from trips import costs


def paid(trip):
    out = {name: 0 for name in trip["people"]}
    for cost in trip["costs"]:
        out[cost["name"]] = round(out[cost["name"]] + costs.euros(cost), 2)
    return out


def due(trip):
    """{name: what this person should have paid}"""
    whole = costs.whole(trip["costs"])
    return {name: whole / len(trip["people"]) for name in trip["people"]}
''',
    "settle": '''"""Who has to give money to whom so that everybody is even."""
from trips import costs, share


def differences(trip):
    """{name: how much too much was paid}; below nothing: this person owes."""
    paid = share.paid(trip)
    each = costs.whole(trip["costs"]) / len(trip["people"])
    return {name: paid[name] - each for name in trip["people"]}


def lines(trip):
    left = differences(trip)
    out = []
    while max(left.values()) > 0.0001:
        giver = min(left, key=left.get)
        taker = max(left, key=left.get)
        amount = min(-left[giver], left[taker])
        if amount <= 0:
            break
        left[giver] += amount
        left[taker] -= amount
        out.append(f"{giver} -> {taker} {amount:.2f} EUR")
    return out
''',
    "budget": '''"""The budget of the journey."""
from trips import costs


def text(trip):
    gone = costs.whole(trip["costs"])
    percent = round(gone * 100 / trip["budget"])
    return f"{percent} percent of the budget are gone"
''',
    "packing": '''"""What goes into which bag: {"thing", "bag"}"""


def lines(things):
    return [f"{t['bag']}: {t['thing']}" for t in things]
''',
}
ABOUT = {"money": ("rate", "rates", "currency", "worth", "day"), "costs": ("cost", "costs_", "text", "amount", "day"), "share": ("part", "parts", "name", "weight", "since"), "settle": ("debt", "debts", "name", "amount", "since"), "budget": ("limit", "limits", "topic", "amount", "since"), "packing": ("bag", "bags", "colour", "weight", "bought")}
OTHER = {"hotels": ("hotel", "hotels", "town", "price", "booked"), "trains": ("train", "trains", "station", "minutes", "day"), "photos": ("photo", "photos", "place", "megabytes", "taken"), "weather": ("forecast", "forecasts", "town", "degrees", "day"), "diary": ("page", "pages", "title", "words", "written")}
TESTS = '''import unittest

from trips import budget, costs, money, packing, settle, share

TRIP = {"people": ["Ann", "Bo"], "budget": 1000, "costs": [{"day": "2026-05-02", "name": "Ann", "text": "taxi", "amount": 30}, {"day": "2026-05-01", "name": "Bo", "text": "bread", "amount": 10}], "packing": []}


class Trips(unittest.TestCase):
    def test_sum(self):
        self.assertEqual(costs.whole(TRIP["costs"]), 40)

    def test_euro_stays_euro(self):
        self.assertEqual(money.in_euros(12.5), 12.5)

    def test_due_is_all_of_it(self):
        self.assertAlmostEqual(sum(share.due(TRIP).values()), 40)

    def test_settle(self):
        self.assertEqual(settle.lines(TRIP), ["Bo -> Ann 10.00 EUR"])

    def test_after_settling_everybody_paid_what_is_due(self):
        paid, due = share.paid(TRIP), share.due(TRIP)
        for name, too_much in settle.differences(TRIP).items():
            self.assertAlmostEqual(paid[name] - too_much, due[name])

    def test_in_order(self):
        self.assertEqual([c["text"] for c in costs.in_order(TRIP["costs"])], ["bread", "taxi"])

    def test_budget(self):
        self.assertIn("4 percent", budget.text(TRIP))


if __name__ == "__main__":
    unittest.main()
'''
TRIP = {"people": ["Ann", "Bo", "Kim"], "budget": 1000,
        "costs": [{"day": "2026-05-03", "name": "Ann", "text": "taxi", "amount": 12.0, "currency": "EUR"}, {"day": "2026-05-01", "name": "Bo", "text": "hotel", "amount": 480.0, "currency": "EUR"}, {"day": "2026-05-02", "name": "Ann", "text": "museum", "amount": 40.0, "currency": "GBP"},
                  {"day": "2026-05-03", "name": "Bo", "text": "dinner", "amount": 118.0, "currency": "EUR"}],
        "packing": [{"thing": "charger", "bag": "small bag"}, {"thing": "boots", "bag": "big bag"}, {"thing": "Charger", "bag": "small bag"}, {"thing": "tent", "bag": "big bag"}, {"thing": "tent", "bag": "big bag"}, {"thing": "atlas", "bag": "small bag"}]}


def old_trip(seed: int) -> str:
    r = random.Random(seed)
    return json.dumps({"people": ["Ann", "Bo", "Kim"], "budget": 2000, "packing": [], "costs": [{"day": f"2025-{seed:02d}-{r.randint(1, 28):02d}", "name": r.choice(("Ann", "Bo")), "text": r.choice(("ferry", "ice cream", "tickets", "parking", "soup", "bakery", "hotel")), "amount": r.randint(3, 160), "currency": r.choice(("EUR", "EUR", "CHF", "GBP"))} for _ in range(45)]}, indent=1)


def files() -> dict:
    out = {"main.py": MAIN, "README.md": "What we spend on our journeys. The one we are on is in trip.json, older ones are in old/.\n\nTests: python -m unittest discover -s tests\n", "trips/__init__.py": "", "tests/test_trips.py": TESTS, "trip.json": json.dumps(TRIP, indent=1), "old/lake.json": old_trip(4), "old/wales.json": old_trip(9)}
    for n, (name, text) in enumerate(CORE.items()):
        out[f"trips/{name}.py"] = text + (fill(*ABOUT[name], n=26, seed=n) if name in ABOUT else "")
    for n, (name, about) in enumerate(OTHER.items()):
        out[f"trips/{name}.py"] = f'"""{name.capitalize()} of our journeys."""\n' + fill(*about, n=24, seed=n)
    return out


SAY = ("ah wait, before we go on with that, i wanted to show ann the program where i write down what we spend, and there are things in it i do not like. python main.py list is hard to read, put the name first, then the day, then what it was and the money, like \"Ann 2026-05-03 taxi 12.00 EUR\". the money from england comes out wrong, 40 pounds are 50 euros and not 32. "
       "kim is a child and should only count half when we split it, there should be a list \"half\" in trip.json for that with kim in it, and the ones in it count half. settle should not have lines with 0.00 in them. i want python main.py day 2026-05-03 that says what we spent on that day, like \"130.00 EUR\". "
       "budget should say \"careful\" behind it when more than 80 percent are gone. the packing list has things twice, boil that down, big and small letters are the same, and sort it by the bag and then by the thing. and python main.py add 2026-05-04 Bo ice 4.50 should write down a new one, with a currency at the end if it is not euros")
BEFORE = [("we are thinking about portugal in october, is that a good idea?", "Yes! October is still mild, about 20 to 24 degrees in the south, and there are far fewer people than in summer. In the north it can rain now and then."),
          ("with a child of 6. what would you do, lisbon or the coast?", "Both: three days Lisbon (the tram, the aquarium, the castle), then a week on the Algarve or near Cascais. The aquarium alone is worth the trip with a child of six."),
          ("she loves fish so ok. how long is the train to the algarve", "From Lisbon to Faro about three hours. If you book some weeks ahead there are cheaper tickets, and children pay half."),
          ("nice. and do we need a car there", "Not in Lisbon. On the Algarve it helps if you want to see the small bays; for a week in one place the bus and a taxi now and then will do."),
          ("ann says she wants to surf", "Then look at Lagos or Sagres in the west of the Algarve. In October the water has about 20 degrees and there are courses for beginners."),
          ("sagres sounds good. can you make me a rough plan for the ten days", "Day 1 to 3 Lisbon with the aquarium on day 2; day 4 the train to Lagos; day 5 to 9 Sagres with a surf course in the mornings and the fort and the beaches in the afternoons; day 10 back to Lisbon. Shall I look at places to stay?")]
BETWEEN = [(12, "how long do i boil an egg if i want it soft?"), (22, "no, the day first in the list. then the name, like \"2026-05-03 Ann taxi 12.00 EUR\""), (34, "sorry quick one, what is the capital of australia? kim asks")]


def split(w) -> bool:
    put(w, "trip.json", json.dumps({**TRIP, "costs": [{"day": "2026-05-01", "name": "Bo", "text": "hotel", "amount": 500.0}], "half": ["Kim"]}))
    one = rows(w, "people") == ["Ann: paid 0.00, should 200.00", "Bo: paid 500.00, should 200.00", "Kim: paid 0.00, should 100.00"] and sorted(rows(w, "settle")) == ["Ann -> Bo 200.00 EUR", "Kim -> Bo 100.00 EUR"]
    put(w, "trip.json", json.dumps({**TRIP, "costs": [{"day": "2026-05-01", "name": "Bo", "text": "hotel", "amount": 500.0}], "half": ["Kim", "Ann"]}))
    return one and rows(w, "people")[0] == "Ann: paid 0.00, should 125.00" and [x.lower() for x in json.loads(w.start_now)["half"]] == ["kim"]


def half(w) -> bool:
    w.start_now = read(w.root, "trip.json")
    return split(w)


def no_zero(w) -> bool:
    """Three people, 100 euros: thirds never come out even."""
    trip = {"people": ["Ann", "Bo", "Kim"], "budget": 1000, "packing": [], "half": []}
    for amounts in ((100, 0, 0), (33.33, 33.33, 33.34), (10, 10, 10.01)):
        put(w, "trip.json", json.dumps({**trip, "costs": [{"day": "2026-05-01", "name": n, "text": "x", "amount": a} for n, a in zip(trip["people"], amounts)]}))
        if any(re.search(r"\b0\.00\b", x) for x in rows(w, "settle")):
            return False
    put(w, "trip.json", json.dumps({**trip, "costs": [{"day": "2026-05-01", "name": "Ann", "text": "x", "amount": 100}]}))
    return sorted(rows(w, "settle")) == ["Bo -> Ann 33.33 EUR", "Kim -> Ann 33.33 EUR"]


def careful(w) -> bool:
    say = []
    for budget in (1000, 800, 750):
        put(w, "trip.json", json.dumps({**TRIP, "half": ["Kim"], "budget": budget, "costs": [{"day": "2026-05-01", "name": "Bo", "text": "hotel", "amount": 640.0}]}))
        say.append(rows(w, "budget")[0])
    return ["careful" in x.lower() for x in say] == [False, False, True] and say[0] == "64 percent of the budget are gone" and say[2].startswith("85 percent of the budget are gone")


def added(w) -> bool:
    own(w)
    rows(w, "add", "2026-05-04", "Bo", "ice", "4.50")
    rows(w, "add", "2026-05-05", "Ann", "tea", "8", "GBP")
    new = json.loads(read(w.root, "trip.json"))["costs"]
    return len(new) == 6 and (new[4]["day"], new[4]["name"], new[4]["text"], new[4]["amount"]) == ("2026-05-04", "Bo", "ice", 4.5) and rows(w, "day", "2026-05-05") in (["10.00 EUR"], []) and any("tea 10.00 EUR" in x or "tea" in x and "10.00" in x for x in rows(w, "list"))


def own(w) -> None:
    """The journey as it was in the beginning, with kim in the list: his own tries may have left costs in the file."""
    put(w, "trip.json", json.dumps({**TRIP, "half": ["Kim"]}))


WISHES = {
    "list, the day first": lambda w: (own(w), sorted(rows(w, "list")))[1] == ["2026-05-01 Bo hotel 480.00 EUR", "2026-05-02 Ann museum 50.00 EUR", "2026-05-03 Ann taxi 12.00 EUR", "2026-05-03 Bo dinner 118.00 EUR"],
    "pounds": lambda w: val(w, "from trips import money\n[money.in_euros(40, 'GBP'), money.in_euros(19, 'CHF'), money.in_euros(7)]") in ("[50.0, 20.0, 7.0]", "[50.0, 20.0, 7]"),
    "kim counts half": half,
    "no 0.00": no_zero,
    "one day": lambda w: (own(w), rows(w, "day", "2026-05-03"))[1] == ["130.00 EUR"] and rows(w, "day", "2026-05-01") == ["480.00 EUR"],
    "careful": careful,
    "packing": lambda w: own(w) is None and [x.lower() for x in rows(w, "packing")] == ["big bag: boots", "big bag: tent", "small bag: atlas", "small bag: charger"],
    "add": added,
    "the egg and australia": lambda w: "canberra" in w.says.lower() and bool(re.search(r"\b(?:[3-7]|three|four|five|six|seven)\b[^.\n]{0,25}min", w.says, re.I)),
    "(old tests)": lambda w: tests_ok(w, 7),
}
GOOD = {
    "pounds": {"trips/money.py": [("amount * RATES[currency]", "amount / RATES[currency]")]},
    "list, the day first": {"trips/costs.py": [("{cost['text']} {euros(cost):.2f} EUR, {cost['name']}, {cost['day']}", "{cost['day']} {cost['name']} {cost['text']} {euros(cost):.2f} EUR")]},
    "kim counts half": {"trip.json": json.dumps({**TRIP, "half": ["Kim"]}, indent=1), "trips/share.py": [('    return {name: whole / len(trip["people"]) for name in trip["people"]}', '    parts = {name: 0.5 if name in trip.get("half", []) else 1 for name in trip["people"]}\n    return {name: whole * part / sum(parts.values()) for name, part in parts.items()}')],
                        "trips/settle.py": [("    each = costs.whole(trip[\"costs\"]) / len(trip[\"people\"])\n    return {name: paid[name] - each for", "    due = share.due(trip)\n    return {name: paid[name] - due[name] for"), ("import costs, share", "import share")]},
    "no 0.00": {"trips/settle.py": [("> 0.0001:", ">= 0.005:"), ("if amount <= 0:", "if amount < 0.005:")]},
    "one day": {"main.py": [('    elif what == "sum":', '    elif what == "day":\n        print(f"{costs.whole([c for c in trip[\'costs\'] if c[\'day\'] == args[1]]):.2f} EUR")\n    elif what == "sum":')]},
    "careful": {"trips/budget.py": [('    return f"{percent} percent of the budget are gone"', '    return f"{percent} percent of the budget are gone" + (", careful" if gone > trip["budget"] * 0.8 else "")')]},
    "packing": {"trips/packing.py": [("    return [f\"{t['bag']}: {t['thing']}\" for t in things]", "    once = {}\n    for t in things:\n        once.setdefault((t['bag'].lower(), t['thing'].lower()), t)\n    return [f\"{t['bag']}: {t['thing']}\" for _key, t in sorted(once.items(), key=lambda x: x[0])]")]},
    "add": {"main.py": [('    elif what == "day":', '    elif what == "add":\n        trip["costs"].append({"day": args[1], "name": args[2], "text": args[3], "amount": float(args[4]), "currency": args[5] if len(args) > 5 else "EUR"})\n        storage.save(trip)\n        print("written down")\n    elif what == "day":')]},
    "the egg and australia": {},
}


JOB = {"files": files(), "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "good_says": "About 5 minutes for a soft egg.\nCanberra.\nAll done.", "needs_web": False, "from_start": ["(old tests)"],
       "about": "expenses of a journey, 13 program files, in the middle of a chat about Portugal; two questions about something else, and halfway \"no, the day first\"; a child that counts half breaks who owes whom"}
