"""Short tests for finding facts, part 2: reckon with what stands in a text, connect names, follow rules with exceptions."""
from __future__ import annotations

from .bank import Q, case
from .facts_1 import NONE, ONLY, digits, people
from .gen import DAYS, LETTERS, MONTHS, NAMES, THINGS, TOWNS, and_, clock, form, lines, low, many, number, same_list, same_set


@case("facts", "sum_story", 3)
def sum_story(r):
    """Spending told in sentences: what counts, what was given back, what was for something else."""
    who, trip, home = r.choice(NAMES), r.choice(TOWNS), "the garden"
    n = [r.randrange(12, 95) for _ in range(9)]
    back = r.randrange(5, n[3] - 4)
    rows = [f"the train to {trip}, {n[0]} dollars", f"the hotel in {trip}, two nights at {n[1]} dollars each", f"seeds for {home}, {n[2]} dollars", f"a ticket for the museum in {trip}, {n[3]} dollars; {back} dollars of it came back because one hall was closed", f"a dinner in {trip} for {n[4] * 3} dollars, of which two friends paid their thirds",
            f"a new lock for the front door, {n[5]} dollars", f"a guide book about {trip}, {n[6]} dollars, given back to the shop unread for the full price"]
    right = n[0] + 2 * n[1] + n[3] - back + n[4]
    text = f"What {who} paid in {r.choice(MONTHS)}: " + "; ".join(r.sample(rows, 7)) + f".\n\nWhat did the trip to {trip} cost {who} in the end, in dollars?"
    return Q(text, lambda a: "" if number(a["dollars"]) == right else f"{a['dollars']}, right is {right}", {"dollars": right}, [{"dollars": right + back}, {"dollars": right + n[6]}, {"dollars": right - n[1]}, {"dollars": right + 2 * n[4]}], form(dollars="number"))


@case("facts", "contract", 3)
def contract(r):
    """A rule, exceptions, and exceptions to the exceptions."""
    base, late, days, free = r.randrange(20, 60, 5), r.randrange(3, 9), r.randrange(10, 20), r.randrange(2, 5)
    member, cap = r.choice((25, 50)), r.randrange(4, 7)
    text_rule = (f"1. The loan of a machine costs {base} dollars for up to {days} days.\n2. Each day after that costs {late} dollars.\n3. The first {free} late days are free for members. This does not hold for machines of group B.\n4. Members pay {member}% less for the loan (1). Late days (2) are not made cheaper.\n"
                 f"5. For late days nobody pays more than {cap * late} dollars in all, members nor others. For machines of group B there is no such limit.")
    cases = [(m, g, days + d) for m in (True, False) for g in "AB" for d in (free - 1, free + 2, cap + free + 3)]

    def cost(m, g, d):
        over = max(0, d - days - (free if m and g == "A" else 0)) * late
        return base * (100 - member * m) / 100 + (min(over, cap * late) if g == "A" else over)
    m, g, d = r.choice([c for c in cases if c[0] or c[1] == "B"])
    who, right = r.choice(NAMES), cost(m, g, d)
    text = f"{text_rule}\n\n{who} is {'a member' if m else 'no member'} and brings a machine of group {g} back after {d} days. What does {who} pay, in dollars?"
    bad = {cost(not m, g, d), cost(m, "A" if g == "B" else "B", d), base + (d - days) * late} - {right}
    return Q(text, lambda a: "" if abs(number(a["dollars"]) - right) < .005 else f"{a['dollars']}, right is {right:g}", {"dollars": right}, [{"dollars": x} for x in bad], form(dollars="number"))


@case("facts", "longest_gap", 3)
def longest_gap(r):
    """Dates out of order, over the end of a month."""
    who = r.sample(NAMES, 3)
    m = r.randrange(0, 11)
    long = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m]
    while True:
        days = {w: sorted(r.sample(range(1, long + 25), 6)) for w in who}
        gaps = {w: max(b - a for a, b in zip(d, d[1:])) for w, d in days.items()}
        best = max(gaps, key=gaps.get)
        if sorted(gaps.values())[-1] > sorted(gaps.values())[-2] and any(a <= long < b and b - a == gaps[best] for a, b in zip(days[best], days[best][1:])):
            break
    name = lambda d: f"{MONTHS[m]} {d}" if d <= long else f"{MONTHS[m + 1]} {d - long}"      # noqa: E731
    rows = [(d, w) for w in who for d in days[w]]
    r.shuffle(rows)
    text = f"Visits to the garden ({MONTHS[m]} has {long} days this year):\n" + lines(f"- {name(d)}: {w}" for d, w in rows) + "\n\nWho stayed away the longest between two visits that follow each other, and how many days lie from the one date to the next (from the 3rd to the 5th: 2)?"
    other = next(w for w in who if w != best)
    return Q(text, lambda a: "" if a["who"] == best and a["days"] == gaps[best] else f"{a['who']} {a['days']}, right is {best} {gaps[best]}", {"who": best, "days": gaps[best]}, [{"who": other, "days": gaps[other]}, {"who": best, "days": gaps[best] - 1}], form(who=who, days="integer"))


@case("facts", "same_person", 3)
def same_person(r):
    """One person under a name, a nickname and a number."""
    names = people(r, 4)
    nick = r.sample(["Red", "Doc", "Tiny", "Ace", "Moss", "Pike"], 4)
    num = [str(x) for x in r.sample(range(100, 999), 4)]
    x, y = names[0], names[1]
    links = [f"{x} has customer number {num[0]}.", f"{nick[0]} is what everybody calls number {num[0]}.", f"{y} has customer number {num[1]}, not {num[0]} as the old list says.", f"{nick[1]} is {y}'s nickname.", f"{names[2]} has customer number {num[2]}.", f"{names[3]} is called {nick[3]}."]
    items = r.sample(THINGS, 9)
    by = [x, nick[0], f"number {num[0]}", y, nick[1], f"number {num[1]}", names[2], f"number {num[2]}", nick[3]]
    orders = r.sample(list(zip(items, by)), 9)
    want = sorted(items[:3])
    text = lines(f"- {k}" for k in r.sample(links, 6)) + "\n\nOrders:\n" + lines(f"- {i}: for {w}" for i, w in orders) + f"\n\nWhat did {x} order in all?"
    return Q(text, lambda a: "" if same_set(a["items"], want) else f"{sorted(a['items'])}, right is {want}", {"items": want}, [{"items": want[:2]}, {"items": [*want, items[5]]}], form(items=many(items)))


@case("facts", "top_in_group", 2)
def top_in_group(r):
    """The highest number, but only among those that count."""
    towns, kinds = r.sample(TOWNS, 4), ("cash", "card")
    while True:
        rows = [(r.randrange(1, 29), r.choice(towns), r.choice(kinds), r.randrange(100, 990)) for _ in range(24)]
        day = r.randrange(8, 20)
        hits = [x for x in rows if x[1] == towns[0] and x[2] == "card" and x[0] >= day]
        if len(hits) >= 3 and len({x[3] for x in rows}) == 24 and max(rows, key=lambda x: x[3]) not in hits and max((x for x in rows if x[1] == towns[0]), key=lambda x: x[3]) not in hits:
            break
    top = max(hits, key=lambda x: x[3])
    m = r.choice(MONTHS)
    text = "day | town | paid by | dollars\n" + lines(f"{m} {a} | {b} | {c} | {d}" for a, b, c, d in rows) + f"\n\nWhat is the highest amount paid by card in {towns[0]} from {m} {day} on ({m} {day} counts)?"
    wrong = max((x for x in rows if x[1] == towns[0]), key=lambda x: x[3])[3]
    return Q(text, lambda a: "" if a["dollars"] == top[3] else f"{a['dollars']}, right is {top[3]}", {"dollars": top[3]}, [{"dollars": wrong}], form(dollars="integer"))


@case("facts", "in_order", 2)
def in_order(r):
    """What happened in which order, told backwards and forwards."""
    a = r.sample(["the bell rang", "the light went out", "the dog barked", "the phone rang", "a car left", "the door closed", "the alarm began"], 6)
    ids = dict(zip(r.sample(LETTERS[:6], 6), r.sample(a, 6)))
    letter = {v: k for k, v in ids.items()}
    t, g = r.randrange(20 * 60, 22 * 60), [r.randrange(3, 14) for _ in range(5)]
    text = (f"What a neighbor says about the evening: \"At {clock(t)} {a[2]}, I looked at the clock. {g[1]} minutes before that {a[1]}. The first thing of all was that {a[0]}, a good while earlier. After I had looked at the clock it took {g[2]} minutes until {a[3]}. "
            f"When {a[5]}, I was in bed already, that was the last I heard. Oh, and {a[4]}, that was between the last two things I told you with minutes and my going to bed.\"").replace("between the last two things I told you with minutes and my going to bed", f"after {a[3]} and before I went to bed")
    want = [letter[x] for x in a]
    return Q(text + "\n\nPut these in the order in which they happened:\n" + lines(f"{k}: {ids[k]}" for k in sorted(ids)), lambda x: "" if same_list(x["order"], want) else f"{x['order']}, right is {want}", {"order": want}, [{"order": [want[2], want[1], want[0], *want[3:]]}], form(order=many(sorted(ids))))


@case("facts", "long_file", 3)
def long_file(r):
    """A long description, four questions at once; one has no answer, one was corrected at the end."""
    rooms = r.sample(["north hall", "south hall", "small hall", "glass room", "tower room", "green room", "blue room", "round room"], 8)
    row, facts = [], {}
    for x in rooms:
        f = {"seats": r.randrange(20, 400), "key": f"{r.choice('ABCD')}{r.randrange(10, 99)}", "floor": r.randrange(1, 5), "rent": r.randrange(80, 900, 10)}
        facts[x] = f
        parts = [f"it has {f['seats']} seats", f"its key hangs on hook {f['key']}", f"it lies on floor {f['floor']}", f"it costs {f['rent']} dollars a day"]
        r.shuffle(parts)
        row.append(f"The {x}: {', '.join(parts[:3])}, and {parts[3]}. " + r.choice(("The windows were cleaned in spring.", "The heating is a little loud.", "There is a piano in it.", "The floor is new.", "It has no curtain.")))
    a, b, c, d = r.sample(rooms, 4)
    new = facts[b]["rent"] + 70
    row.append(f"Added later: since January the {b} costs {new} dollars; the {c} has kept its price. The hooks were not changed.")
    dearest = max((x for x in rooms if x != b), key=lambda x: facts[x]["rent"])
    floor = facts[a]["floor"]
    on = sorted(x for x in rooms if facts[x]["floor"] == floor)
    want = {"key": facts[a]["key"], "rent": str(new), "same_floor": on, "size": NONE}
    text = "\n".join(row) + f"\n\n1. key: on which hook hangs the key of the {a}?\n2. rent: what does the {b} cost a day now, in dollars?\n3. same_floor: which rooms lie on floor {floor}? All of them.\n4. size: how many square feet does the {d} have?\n{ONLY}"

    def check(x):
        if low(x["key"]) != low(want["key"]) or low(x["rent"]) == NONE or number(x["rent"]) != new:
            return f"key {x['key']}, rent {x['rent']}, right are {want['key']} and {new}"
        if not same_set(x["same_floor"], on):
            return f"floor {floor}: {x['same_floor']}, right is {on}"
        return "" if low(x["size"]) == NONE else f"size {x['size']} stands nowhere"
    return Q(text, check, want, [{**want, "rent": str(new - 70)}, {**want, "size": str(facts[d]["seats"])}, {**want, "same_floor": [*on, next(x for x in rooms if x not in on)]}], form(key="string", rent="string", same_floor=many(rooms), size="string"))


@case("facts", "open_hours", 2)
def open_hours(r):
    """Opening hours in words: is it open then?"""
    noon, late = r.choice((12, 13)), r.randrange(19, 22)
    off = r.choice(DAYS[:3])
    long = r.choice([d for d in DAYS[:5] if d != off])
    text = (f"The library is open on weekdays from 9:00 to 18:00, with a break from {noon}:00 to {noon + 1}:00. On {long}s it stays open until {late}:00 and has no break. On {off}s it opens only at 14:00, then without a break. On Saturdays it is open from 10:00 to 14:00, except on the first Saturday of a month, when it is closed. On Sundays it is always closed.")
    day = lambda d: d if d in (off, long) else "day"      # noqa: E731
    hours = {"day": [(540, noon * 60), (noon * 60 + 60, 1080)], long: [(540, late * 60)], off: [(840, 1080)]}
    plain = next(d for d in DAYS[:5] if d not in (off, long))
    asks = [(off, 10 * 60 + 30), (off, 15 * 60), (long, noon * 60 + 20), (long, 18 * 60 + 30), (plain, noon * 60 + 20), (plain, 17 * 60 + 45), (plain, 18 * 60 + 15)]
    asks = r.sample(asks, 5)
    sat = r.choice(((5, False), (11, True), (18, True), (3, False)))
    want = {f"q{i}": any(a <= t < b for a, b in hours[day(d)]) for i, (d, t) in enumerate(asks, 1)} | {"q6": sat[1]}
    rows = [f"q{i}: {d}, {clock(t)}" for i, (d, t) in enumerate(asks, 1)] + [f"q6: Saturday the {sat[0]}{'rd' if sat[0] == 3 else 'th'}, 11:00"]
    return Q(text + "\n\nIs it open at these times? true or false for each:\n" + lines(rows), lambda a: next((f"{k}: {a[k]}, right is {v}" for k, v in want.items() if a[k] is not v), ""), want, [{**want, k: not v} for k, v in want.items()], form(**dict.fromkeys(want, "boolean")))
