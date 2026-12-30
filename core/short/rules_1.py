"""Short tests for following rules, part 1: an exact result, reached by doing exactly what was said. The answer is plain text; the checker is only strict about what the question is strict about."""
from __future__ import annotations

import json
import re

from .bank import Q, case, found_json
from .gen import DAYS, FOODS, MONTHS, NAMES, THINGS, TOWNS, and_, lines, low, number

ONLY = "Answer with the result only, no sentence before or after it."


def bare(text: str) -> str:
    """Without a fence around it: that is how many models hand over a text."""
    m = re.fullmatch(r"(?s)\s*```[\w-]*\n(.*?)\n?```\s*", text)
    return (m[1] if m else text).strip()


def rows_of(text: str) -> list[str]:
    return [x.rstrip() for x in bare(text).splitlines() if x.strip()]


def exact(want: str):
    """The same lines; blanks at the end of a line and empty lines do not matter."""
    def check(text):
        got, right = rows_of(text), rows_of(want)
        if got == right:
            return ""
        return next((f"line {n}: {g!r}, right is {w!r}" for n, (g, w) in enumerate(zip(got, right), 1) if g != w), f"{len(got)} lines instead of {len(right)}")
    return check


@case("rules", "list_form", 1)
def list_form(r):
    items = r.sample(FOODS, 7)
    out = r.choice(items)
    sep = r.choice((" | ", " / ", " + "))
    want = sep.join(sorted(i.upper() for i in items if i != out))
    text = f"{', '.join(items)}\n\nWrite these in the order of the alphabet, in capital letters, on one line, with \"{sep}\" between them. Leave out {out}. {ONLY}"
    bad = [sep.join(i.upper() for i in items if i != out), want.lower(), sep.join(sorted(i.upper() for i in items))]
    return Q(text, exact(want), want, [b for b in bad if b != want])


@case("rules", "house_style", 2)
def house_style(r):
    """Dates and money in one way of writing."""
    rows, want = [], []
    for name in r.sample(NAMES, 6):
        m, d, y, cents = r.randrange(12), r.randrange(1, 29), r.randrange(2019, 2027), r.randrange(100, 250000)
        dollars = f"{cents // 100}.{cents % 100:02d}"
        a = r.choice((f"{MONTHS[m]} {d}, {y}", f"{d} {MONTHS[m][:3]} {y}", f"{m + 1}/{d}/{y}"))
        b = r.choice((f"${dollars}", f"{dollars} dollars", f"USD {cents // 100:,}.{cents % 100:02d}"))
        rows.append(f"{name}; {a}; {b}")
        want.append(f"{y}-{m + 1:02d}-{d:02d} {name}: {dollars}")
    want.sort()
    text = lines(rows) + f"\n\n(Dates with / are month/day/year.) Write each line like this: 2024-03-09 Name: 1234.50\nSo: year-month-day with two digits each, the name, a colon, the amount with two digits after the point, no commas and no sign for the money. The earliest date first. {ONLY}"
    return Q(text, exact("\n".join(want)), "\n".join(want), ["\n".join(reversed(want)), "\n".join(want).replace("-0", "-", 1) if "-0" in "\n".join(want) else "\n".join(want[1:])])


@case("rules", "first_match", 3)
def first_match(r):
    """Sorting parcels: the first rule that fits counts."""
    a, b, far = r.randrange(5, 12), r.randrange(20, 30), r.choice(TOWNS)
    rule = [("fragile and heavier than {b} kg: box R", lambda p: p["f"] and p["kg"] > b, "R"), (f"to {far}: box S, but not when it is fragile", lambda p: p["to"] == far and not p["f"], "S"), ("fragile: box T", lambda p: p["f"], "T"), (f"up to {a} kg and paid: box U", lambda p: p["kg"] <= a and p["paid"], "U"), ("not paid: box V", lambda p: not p["paid"], "V"), ("all others: box W", lambda p: True, "W")]
    while True:
        ps = [{"f": r.random() < .4, "kg": r.choice((a, a + 1, a - 2, b, b + 1, b + 5)), "to": far if r.random() < .4 else r.choice([t for t in TOWNS if t != far]), "paid": r.random() < .6} for _ in range(8)]
        box = [next(x for _t, ok, x in rule if ok(p)) for p in ps]
        if len(set(box)) >= 5:
            break
    text = "Rules, the first one that fits counts:\n" + lines(f"{n}. {t.replace('{b}', str(b))}" for n, (t, *_x) in enumerate(rule, 1)) + "\n\nParcels:\n" + lines(f"{n}: {p['kg']} kg, to {p['to']}{', fragile' if p['f'] else ''}, {'paid' if p['paid'] else 'not paid'}" for n, p in enumerate(ps, 1))
    text += "\n\nWhich box for each parcel? Eight letters in the order of the parcels, without blanks, such as RSTUVWRS. Only these letters."
    want = "".join(box)
    first = "".join("S" if p["to"] == far else x for p, x in zip(ps, box))
    return Q(text, lambda t: "" if bare(t).strip(" .") == want else f"{bare(t)[:80]}, right is {want}", want, [x for x in {first, want[::-1], want.lower()} if x != want])


@case("rules", "chain", 3)
def chain(r):
    """Seven small changes one after the other; a slip in one shows in the end."""
    n = r.sample(range(2, 60), 9)
    k, add, cut = r.randrange(3, 6), r.randrange(4, 15), r.randrange(40, 60)
    steps = [("Turn the list round, so that the last number is first.", lambda x: x[::-1]), (f"Take out every number that can be divided by {k}.", lambda x: [i for i in x if i % k]), (f"Add {add} to the first number and to the last number.", lambda x: [x[0] + add, *x[1:-1], x[-1] + add] if len(x) > 1 else [x[0] + 2 * add]),
             ("Swap the second and the third number.", lambda x: [x[0], x[2], x[1], *x[3:]]), (f"Replace every number above {cut} by {cut}.", lambda x: [min(i, cut) for i in x]), ("Put the sum of all numbers at the end.", lambda x: [*x, sum(x)]), ("Take out the largest number that stands before the sum; when it is there twice, the first of the two.", lambda x: [*x[:(j := x[:-1].index(max(x[:-1])))], *x[j + 1:]])]
    while sum(1 for i in n if i % k) < 5:
        n = r.sample(range(2, 60), 9)
    got, slips = n, []
    for i, (_t, f) in enumerate(steps):
        got = f(got)
    for skip in (1, 3, 6):
        x = n
        for i, (_t, f) in enumerate(steps):
            x = x if i == skip else f(x)
        slips.append(x)
    say = lambda x: ", ".join(map(str, x))            # noqa: E731
    text = f"Begin with this list: {say(n)}\nDo this, each step with the result of the one before:\n" + lines(f"{i}. {t}" for i, (t, _f) in enumerate(steps, 1)) + f"\n\nWhich list is there at the end? Numbers with commas between them. {ONLY}"
    return Q(text, lambda t: "" if [int(x) for x in re.findall(r"-?\d+", bare(t))] == got else f"{bare(t)[:100]}, right is {say(got)}", say(got), [say(x) for x in slips if x != got])


@case("rules", "stop_first", 2)
def stop_first(r):
    """A condition that turns the whole job round, in the middle of the text."""
    limit = r.randrange(70, 90)
    names = r.sample(TOWNS, 6)
    over = r.random() < .5
    value = {n: r.randrange(20, limit - 5) for n in names}
    value[names[0]] = limit                           # just at the limit: not above it
    if over:
        value[names[3]] = limit + r.randrange(1, 9)
    order = r.sample(names, 6)
    top = max(value.values())
    text = f"Fill level of the tanks in percent:\n" + lines(f"- {n}: {value[n]}" for n in order) + f"\n\nWrite one line for each tank, the fullest first, like this: Name 55%. If a tank is above {limit}%, do not write the list at all, only the word STOP and the name of that tank, like this: STOP Name. {ONLY}"
    full = "\n".join(f"{n} {v}%" for n, v in sorted(value.items(), key=lambda x: -x[1]))
    want = f"STOP {names[3]}" if over else full

    def check(t):
        got = rows_of(t)
        if over or not got or got[0].startswith("STOP"):
            return exact(want)(t)
        same = [(low(x.rsplit(" ", 1)[0]), number(x.rsplit(" ", 1)[1].rstrip("%"))) for x in got]
        if sorted(same) != sorted((low(n), float(v)) for n, v in value.items()) or not all("%" in x for x in got):
            return "other lines than asked for"
        return "" if [v for _n, v in same] == sorted(value.values(), reverse=True) else "not the fullest first"
    return Q(text, check, want, [full if over else f"STOP {names[0]}", f"{want}\nSTOP" if over else "\n".join(f"{n} {value[n]}%" for n in sorted(order))] if top else [])


@case("rules", "json_exact", 2)
def json_exact(r):
    """A form with fixed fields: no field more, and null where nothing is known."""
    rows, want = [], []
    for n in r.sample(NAMES, 4):
        age, town, pet = r.choice((None, r.randrange(20, 80))), r.choice((None, r.choice(TOWNS))), r.choice((None, "dog", "cat"))
        say = [f"{n}" + (f" is {age}" if age else "") + (f"{' and' if age else ''} lives in {town}" if town else "") + ("" if age or town else " wrote to us") + "."]
        say += [f"{n} has a {pet}."] if pet else [f"{n} has no pet."] if r.random() < .5 else []
        rows.append(" ".join(say))
        want.append({"name": n, "age": age, "town": town, "pets": 1 if pet else 0 if len(say) > 1 else None})
    text = "\n".join(rows) + "\n\nMake a JSON list of it, one object for each person, in the same order. Fields: name, age (a number), town, pets (a number, how many). null when the text does not say it; 0 only when the text says there are none. No other fields. Answer with the JSON only."

    def check(t):
        got = found_json(t)
        if not isinstance(got, list) or len(got) != 4:
            return "not a list of four"
        return next((f"{g}, right is {w}" for g, w in zip(got, want) if not isinstance(g, dict) or json.dumps(g, sort_keys=True) != json.dumps(w, sort_keys=True)), "")
    lazy = [{**w, "pets": w["pets"] or 0} for w in want]
    bad = [json.dumps([{**w, "age": str(w["age"])} for w in want]), json.dumps(want[::-1])] + ([json.dumps(lazy)] if lazy != want else [])
    return Q(text, check, json.dumps(want), bad)


@case("rules", "his_newest_word", 2)
def his_newest_word(r):
    """Wishes over three messages; the newest one wins where they do not fit together, the others stay."""
    items = r.sample(THINGS, 6)
    prices = dict(zip(items, r.sample(range(5, 95), 6)))
    n = r.choice((3, 4))
    before = [{"role": "user", "content": "Here is a list:\n" + lines(f"{i}: {p} dollars" for i, p in prices.items()) + "\nI will tell you how I want it. Always: one line for each item, the name first, then a blank, then the number without \"dollars\". The cheapest first. Just say ok for now."},
              {"role": "assistant", "content": "ok"}, {"role": "user", "content": f"Put a \"-\" and a blank in front of each line. And only the {n + 1} cheapest ones. Just say ok."}, {"role": "assistant", "content": "ok"}]
    order = sorted(prices.items(), key=lambda x: x[1])
    want = "\n".join(f"- {i} {p}" for i, p in reversed(order[-n:]))
    text = f"No, the other way round: the dearest first, and only the {n} dearest ones. The rest as I said. Now write the list, nothing else."
    bad = ["\n".join(f"{i} {p}" for i, p in reversed(order[-n:])), "\n".join(f"- {i} {p}" for i, p in order[:n]), want.replace(" ", ": ", 2)]
    return Q(text, exact(want), want, [b for b in bad if b != want], before=before)


@case("rules", "only_outside", 2)
def only_outside(r):
    """Replace a word, but not everywhere."""
    old, new = r.choice((("server", "machine"), ("folder", "directory"), ("user", "person")))
    a, b = r.sample(NAMES, 2)
    rows = [f"The {old} is started by {a}.", f"{b} said: \"The {old} is mine.\"", f"    copy {old} backup", f"Each {old} has a name, and each name belongs to one {old}.", f"See the page \"{old} rules\" about {old}s.", f"    print {old}", f"The {old}name stays as it is, {a} says."]
    order = [rows[0], *r.sample(rows[1:], 6)]

    def swap(x, quotes=True, code=True):
        if code and x.startswith("    "):
            return x
        parts = x.split('"') if quotes else [x]
        return '"'.join(re.sub(rf"\b{old}(s?)\b", rf"{new}\1", p) if i % 2 == 0 else p for i, p in enumerate(parts))
    want = "\n".join(map(swap, order))
    text = "\n".join(order) + f"\n\nReplace the word \"{old}\" by \"{new}\" in this text (\"{old}s\" becomes \"{new}s\"). Leave it as it is between quotation marks, in lines that begin with four blanks, and inside of longer words. Change nothing else. {ONLY}"

    def check(t):
        body = re.sub(r"(?s)^\s*```[\w-]*\n|\n?```\s*$", "", t.replace("“", '"').replace("”", '"'))
        got, right = [x.rstrip() for x in body.splitlines() if x.strip()], want.splitlines()
        return "" if got == right else next((f"{g!r}, right is {w!r}" for g, w in zip(got, right) if g != w), f"{len(got)} lines instead of {len(right)}")
    return Q(text, check, want, ["\n".join(swap(x, False) for x in order), "\n".join(swap(x, True, False) for x in order), "\n".join(order), want.replace(f"{old}name", f"{new}name")])
