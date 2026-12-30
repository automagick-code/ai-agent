"""Short tests for finding facts, part 1: messages, lists and minutes in which most lines are about something else. "not there" is an answer too."""
from __future__ import annotations

from .bank import Q, case
from .gen import DAYS, LAST, MONTHS, NAMES, THINGS, TOWNS, and_, clock, form, lines, low, many, number, same_set

NONE = "not there"
ONLY = f"Use only what stands here. Write \"{NONE}\" when the text does not say it."


def people(r, n: int) -> list[str]:
    return [f"{a} {b}" for a, b in zip(r.sample(NAMES, n), r.sample(LAST, n))]


def phone(r) -> str:
    return f"0{r.randrange(200, 990)} {r.randrange(1000, 9999)}"


def digits(text) -> str:
    return "".join(c for c in str(text) if c.isdigit())


@case("facts", "serial", 1)
def serial(r):
    """Numbers that look alike."""
    base = f"{r.choice('ABCDEFGH')}{r.choice('KLMNPRST')}"
    core = [str(r.randrange(10)) for _ in range(6)]
    codes = set()
    while len(codes) < 14:
        c = core[:]
        for _ in range(r.choice((1, 2))):
            c[r.randrange(6)] = str(r.randrange(10))
        codes.add(f"{base}-{''.join(c[:3])}-{''.join(c[3:])}")
    rows = [(r.choice(THINGS), t, code) for t, code in zip(r.sample([f"{a}, room {n}" for a in TOWNS[:7] for n in (1, 2)], 14), sorted(codes, key=lambda _: r.random()))]
    pick = r.choice(rows)
    text = "Devices and where they stand:\n" + lines(f"- {t}: {thing}, number {code}" for thing, t, code in rows) + f"\n\nWhich number has the device in {pick[1]}?"
    return Q(text, lambda a: "" if low(a["number"]) == low(pick[2]) else f"{a['number']}, right is {pick[2]}", {"number": pick[2]}, [{"number": next(c for _t, _p, c in rows if c != pick[2])}], form(number="string"))


@case("facts", "two_steps", 2)
def two_steps(r):
    """The answer stands two steps away from the question."""
    who, towns = people(r, 8), r.sample(TOWNS, 8)
    tel = [phone(r) for _ in who]
    boss = {i: i for i in range(8)} | dict(zip(range(4), r.sample(range(4, 8), 4)))      # who stands in is never away himself
    rows = [f"{towns[i]}: the shop is led by {who[i]}." for i in range(8)] + [f"{who[i]} is away until {r.choice(DAYS)}; {who[boss[i]]} stands in." for i in range(8) if boss[i] != i] + [f"{who[i]} can be reached at {tel[i]}." for i in range(8)]
    at = r.randrange(4)
    r.shuffle(rows)
    right = tel[boss[at]]
    text = "Notes:\n" + lines(f"- {x}" for x in rows) + f"\n\nI need somebody for the shop in {towns[at]} today: the one who leads it, or who stands in. Which telephone number do I call?"
    return Q(text, lambda a: "" if digits(a["number"]) == digits(right) else f"{a['number']}, right is {right}", {"number": right}, [{"number": tel[at]}], form(number="string"))


@case("facts", "last_word", 2)
def last_word(r):
    """A date that is moved several times, told out of order, with another meeting beside it."""
    a, b, c = r.sample(NAMES, 3)
    what, other = r.sample(["the summer party", "the fire drill", "the open day", "the spring clean"], 2)
    d = r.sample(range(3, 28), 5)
    m, o = r.sample(MONTHS[3:9], 2)
    times = sorted(r.sample(range(8 * 60, 18 * 60), 6))
    msgs = [(times[0], a, f"{what} is on {m} {d[0]}."), (times[1], b, f"The hall is taken on {m} {d[0]}, so {what} moves to {m} {d[1]}."), (times[2], c, f"{other} is on {o} {d[2]} now."), (times[3], a, f"Sorry, the {d[1]}th does not work for the band. {what[0].upper()}{what[1:]} is on {m} {d[3]}, the hall is free."),
            (times[4], c, f"Could we do {what} on {m} {d[4]} instead?"), (times[5], a, f"No, we leave it as I wrote last. And {other} stays where it is.")]
    msgs = [(t, w, x[0].upper() + x[1:].replace("1th ", "1st ").replace("2th ", "2nd ").replace("3th ", "3rd ").replace("11st", "11th").replace("12nd", "12th").replace("13rd", "13th")) for t, w, x in msgs]
    r.shuffle(msgs)
    text = "Messages of one day, not in order:\n" + lines(f"[{clock(t)}] {w}: {x}" for t, w, x in msgs) + f"\n\nOn which day is {what}?"

    def check(x):
        return "" if m.lower() in low(x["day"]) and digits(x["day"]) == str(d[3]) else f"{x['day']}, right is {m} {d[3]}"
    return Q(text, check, {"day": f"{m} {d[3]}"}, [{"day": f"{m} {d[4]}"}, {"day": f"{m} {d[1]}"}, {"day": f"{o} {d[2]}"}], form(day="string"))


@case("facts", "missing_fact", 2)
def missing_fact(r):
    """Three questions, one of them has no answer in the text, though something near it stands there."""
    n, town, year = people(r, 2), r.sample(TOWNS, 2), r.randrange(1961, 1994)
    beds, rooms, price = r.randrange(40, 90), r.randrange(20, 39), r.randrange(60, 140)
    text = (f"The guest house in {town[0]} was built in {year} by {n[0]}. It has {rooms} rooms with {beds} beds in all. A night costs {price} dollars, from the third night on {price - 12}. Breakfast is served from 7:00. In {year + 21} {n[1]} took it over and added the garden house, "
            f"in which there are no guest rooms. Dogs cost {r.randrange(5, 11)} dollars a night. The bus from {town[1]} stops in front of the door every {r.choice((20, 30, 40))} minutes, the last one at {r.randrange(20, 23)}:10. The pool was closed in {year + 30}, the sauna is open in winter.")
    asks = {"beds": ("How many beds does the house have?", str(beds)), "third_night": ("What does each night cost from the third night on, in dollars?", str(price - 12)), "breakfast_price": ("What does breakfast cost, in dollars?", NONE), "breakfast_ends": ("Until when is breakfast served?", NONE), "since": ("In which year did the second owner take over?", str(year + 21)),
            "garden_built_by": ("Which year was the pool built?", NONE)}
    gone = r.choice(["breakfast_price", "breakfast_ends", "garden_built_by"])
    keys = r.sample([gone, *r.sample(["beds", "third_night", "since"], 2)], 3)
    want = {f"answer{i}": asks[k][1] for i, k in enumerate(keys, 1)}

    def check(a):
        for k, w in want.items():
            if (low(a[k]) != w) if w == NONE else (low(a[k]) == NONE or number(a[k]) != float(w)):
                return f"{k}: {a[k]}, right is {w}"
        return ""
    return Q(text + "\n\n" + lines(f"{i}. {asks[k][0]}" for i, k in enumerate(keys, 1)) + f"\n{ONLY}", check, want, [{**want, k: "9" if w == NONE else NONE} for k, w in want.items()], form(answer1="string", answer2="string", answer3="string"))


@case("facts", "count_both", 2)
def count_both(r):
    """Count lines for which two things are true."""
    town, state = r.sample(TOWNS, 3), ("delivered", "returned", "on the way")
    while True:
        rows = [(r.randrange(1000, 9999), r.choice(town), r.choice(state), r.randrange(1, 60)) for _ in range(26)]
        t, s, kg = town[0], state[r.randrange(2)], r.choice((15, 20, 25))
        hits = [x for x in rows if x[1] == t and x[2] == s and x[3] > kg]
        if 3 <= len(hits) <= 6 and len({x[0] for x in rows}) == 26:
            break
    text = "Parcels:\n" + lines(f"{a}  {b}, {c}, {d} kg" for a, b, c, d in rows) + f"\n\nWhich parcels to {t} were {'returned' if s == 'returned' else 'delivered'} and weigh more than {kg} kg? Give their numbers."
    want = [str(x[0]) for x in hits]
    near = [str(x[0]) for x in rows if x[1] == t and x[2] == s]
    return Q(text, lambda a: "" if same_set(a["parcels"], want) else f"{a['parcels']}, right is {want}", {"parcels": want}, [{"parcels": want[1:]}] + ([{"parcels": near}] if near != want else []), form(parcels=many("string")))


@case("facts", "who_does_it", 2)
def who_does_it(r):
    """Minutes of a meeting: tasks change hands while they talk."""
    a, b, c, d = r.sample(NAMES, 4)
    t = r.sample(["the flyer", "the drinks", "the music", "the tent", "the chairs", "the insurance"], 4)
    text = (f"Minutes. Present: {a}, {b}, {c}, {d}.\n1. {a} takes {t[0]} and {t[1]}. {b} takes {t[2]}.\n2. {c} says that last year {d} did {t[3]} and {t[1]}, and that this went well. {d} has no time for two things this year, but does {t[3]} again.\n3. {b} has a cousin who knows about {t[0]}. {a} is glad to give it away, {b} takes it.\n"
            f"4. {a} would like {t[2]} in exchange. {b} would rather keep it.\n5. {c} has nothing yet and offers to do {t[3]}. {d} says it is half done already. {c} then takes over {t[1]} from {a}.\n6. {a} brings the cake. The next meeting is on {r.choice(DAYS)}.")
    want = {"q0": b, "q1": c, "q2": b, "q3": d}
    names = [x.removeprefix("the ") for x in t]
    good = {n: want[f"q{i}"] for i, n in enumerate(names)}
    keys = r.sample(names, 4)
    return Q(text + "\n\nWho does what in the end?", lambda x: next((f"{k}: {x[k]}, right is {v}" for k, v in good.items() if x[k] != v), ""), good, [{**good, names[0]: a}, {**good, names[3]: c}, {**good, names[1]: d}], form(**{k: [a, b, c, d] for k in keys}))


@case("facts", "not_done", 2)
def not_done(r):
    """Which ones are left: told in different words, some only by naming those that are not."""
    pcs = r.sample(["reception", "kitchen", "office", "workshop", "library", "storeroom", "cellar", "attic", "garage"], 9)
    done, back, later, failed = pcs[:4], pcs[4], pcs[5:7], pcs[7]
    text = (f"The PCs in the {and_(sorted(pcs))} get the new version.\nTuesday: done in the {done[0]} and the {done[1]}. In the {failed} it broke off at 80%, tried again, broke off again, left for now.\nWednesday: {done[2]}, {back}. The {later[0]} was locked.\n"
            f"Thursday: the one in the {back} no longer prints, so the old version was put back there. {done[3][0].upper()}{done[3][1:]} fine.\nFriday: nobody was there. The {pcs[8]} has had the new version since last week already.")
    want = sorted([back, *later, failed])
    return Q(text + "\n\nWhich PCs do not have the new version on Friday evening?", lambda a: "" if same_set(a["left"], want) else f"{sorted(a['left'])}, right is {want}", {"left": want}, [{"left": sorted([*later, failed])}, {"left": later}, {"left": sorted([*want, pcs[8]])}], form(left=many(pcs)))


@case("facts", "table_text", 2)
def table_text(r):
    """A table and a letter that should say the same: where do they differ?"""
    items = r.sample(THINGS, 8)
    count, price = {i: r.randrange(2, 40) for i in items}, {i: r.randrange(5, 90) for i in items}
    wrong = r.sample(items, 2)
    told = {i: (count[i], price[i]) for i in items}
    told[wrong[0]] = (count[wrong[0]] + r.choice((-1, 1, 10)), price[wrong[0]])
    told[wrong[1]] = (count[wrong[1]], price[wrong[1]] + r.choice((-2, 1, 10)))
    say = [r.choice(("{c} {i}s at {p} dollars each", "{i}s, {c} of them, {p} dollars a piece", "at {p} dollars: {c} {i}s")).format(i=i, c=told[i][0], p=told[i][1]) for i in r.sample(items, 8)]
    text = "Order in the system:\nitem | count | price of one in dollars\n" + lines(f"{i} | {count[i]} | {price[i]}" for i in items) + "\n\nLetter of the customer: \"I ordered " + "; ".join(say) + ".\"\n\nFor which items does the letter differ from the system?"
    return Q(text, lambda a: "" if same_set(a["items"], wrong) else f"{a['items']}, right is {wrong}", {"items": wrong}, [{"items": wrong[:1]}, {"items": [*wrong, next(i for i in items if i not in wrong)]}], form(items=many(items)))
