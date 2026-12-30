"""Short tests for coding, part 1. The checker runs the function against cases that do not stand in the question (sandbox.py) and compares with our own way to do it."""
from __future__ import annotations

import json

from . import sandbox
from .bank import Q, case
from .gen import NAMES, THINGS, clock

END = "Python 3, standard library only. Answer with the whole code in one code block and nothing else."


def same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-6
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return a == b


def ours(source: str, name: str, calls: list) -> list:
    """What our own way gives (our code, run here; copies, so that nothing is changed in the calls)."""
    room: dict = {}
    exec(source, room)                                # noqa: S102
    return [json.loads(json.dumps(room[name](*json.loads(json.dumps(c))))) for c in calls]


def fence(source: str) -> str:
    return f"```python\n{source.strip()}\n```"


def task(name: str, about: str, source: str, calls: list, wrong: list[str], shown: int = 1, given: str = "") -> Q:
    """calls: the first ones (shown) stand in the question as examples. wrong: programs that must not pass. given: a faulty program that is to be repaired."""
    want = ours(source, name, calls)
    examples = "\n".join(f"{name}({', '.join(map(repr, c))}) gives {w!r}" for c, w in zip(calls[:shown], want))

    def check(text):
        got = sandbox.run(sandbox.code_of(text), name, calls)
        if isinstance(got, str):
            return got
        for c, g, w in zip(calls, got, want):
            if "error" in g:
                return f"{name}({str(c)[1:-1][:300]}): {g['error']}"
            if not same(g["ok"], w):
                return f"{name}({str(c)[1:-1][:300]}) gives {str(g['ok'])[:200]}, right is {str(w)[:200]}"
        return ""
    text = f"{about}\n\n" + (f"The program:\n{fence(given)}\n\n" if given else "") + f"Example:\n{examples}\n\n{END}"
    return Q(text, check, fence(source), [*map(fence, wrong), *([fence(given)] if given else [])])


@case("code", "duration", 1)
def duration(r):
    units = dict(r.sample([("h", 60), ("m", 1), ("d", 1440), ("w", 10080)], 3))
    listed = ", ".join(f"{k} = {v} minute{'s' * (v > 1)}" for k, v in units.items())
    src = f"import re\nUNITS = {units}\ndef to_minutes(text):\n    return sum(int(n) * UNITS[u.lower()] for n, u in re.findall(r'(\\d+)\\s*([a-zA-Z])', text))"
    keys = list(units)
    calls = [[f"{r.randrange(1, 9)}{keys[0]} {r.randrange(2, 50)}{keys[1]}"], [f"{r.randrange(10, 90)}{keys[2]}"], [f"{r.randrange(1, 9)} {keys[1].upper()}"], [f"{r.randrange(1, 9)}{keys[2]}{r.randrange(1, 9)}{keys[0]}"], [""], [f"  {r.randrange(1, 9)}{keys[1]}  {r.randrange(1, 9)}{keys[2]} {r.randrange(1, 9)}{keys[0]} "], [f"2{keys[0]} 3{keys[0]}"]]
    return task("to_minutes", f"Write to_minutes(text): a text such as the one in the example becomes a whole number of minutes. Units: {listed}. Large and small letters are the same. Blanks may stand anywhere between numbers and units or be missing. A unit can come twice, then both count. An empty text is 0.", src, calls, [src.replace(".lower()", ""), src.replace("\\s*", "")])


@case("code", "ranges", 2)
def ranges(r):
    gap = r.choice((2, 3, 5))
    src = f"def join(ranges):\n    out = []\n    for a, b in sorted((min(x), max(x)) for x in ranges):\n        if out and a - out[-1][1] <= {gap}:\n            out[-1][1] = max(out[-1][1], b)\n        else:\n            out.append([a, b])\n    return out"
    some = lambda n, top: [[a, a + r.randrange(0, 9)] for a in (r.randrange(0, top) for _ in range(n))]      # noqa: E731
    x = r.randrange(1, 40)
    calls = [[[[x, x + 3], [x + 3 + gap, x + 8 + gap], [x + 40, x + 45]]], [[]], [[[9, 5]]], [[[1, 20], [3, 5], [21 + gap, 22 + gap]]], *[[some(7, 60)] for _ in range(5)], [[[5, 1], [0, 2], [50, 40]]]]
    return task("join", f"Write join(ranges): a list of [from, to] with whole numbers becomes a sorted list without overlaps. Two ranges are also joined when the next one begins at most {gap} after the end of the other (end 4 and begin {4 + gap}: joined; begin {5 + gap}: not). A range can be given the wrong way round, such as [9, 5]; then it means [5, 9]. The list can be in any order and empty.", src, calls,
                [src.replace(f"<= {gap}", f"< {gap}"), src.replace("max(out[-1][1], b)", "b"), src.replace("(min(x), max(x)) for x in ranges", "ranges").replace("sorted(ranges)", "sorted(ranges)")])


@case("code", "places", 2)
def places(r):
    down = r.random() < .5
    src = f"def places(points):\n    order = sorted(points, key=lambda n: ({'-' if down else ''}points[n], n))\n    out = []\n    for i, n in enumerate(order):\n        place = out[-1][0] if i and points[n] == points[order[i - 1]] else i + 1\n        out.append([place, n, points[n]])\n    return out"
    some = lambda n, top: {x: r.randrange(1, top) for x in r.sample(NAMES, n)}      # noqa: E731
    a, b, c = sorted(r.sample(NAMES, 3))
    calls = [[{b: 7, a: 7, c: 3 if down else 9}], [{}], [{a: 4}], *[[some(9, 6)] for _ in range(4)], [some(12, 40)]]
    return task("places", f"Write places(points): points is a dictionary name -> whole number. It gives back a list of [place, name, points], the {'most' if down else 'fewest'} points first. The same number of points means the same place, and the next place is left out for it (1, 1, 3). Those with the same place stand in the order of the alphabet.", src, calls,
                [src.replace("i + 1", "(out[-1][0] + 1 if out else 1)"), src.replace(", n))", ", ))")])


@case("code", "pages_fix", 1)
def pages_fix(r):
    size = r.randrange(3, 9)
    src = f"SIZE = {size}\ndef page(rows, number):\n    last = max(1, (len(rows) + SIZE - 1) // SIZE)\n    number = min(max(number, 1), last)\n    begin = (number - 1) * SIZE\n    return {{\"rows\": rows[begin:begin + SIZE], \"number\": number, \"of\": last}}"
    bad = f"SIZE = {size}\ndef page(rows, number):\n    last = len(rows) // SIZE + 1\n    if number > last:\n        number = last\n    begin = number * SIZE\n    return {{\"rows\": rows[begin:begin + SIZE], \"number\": number, \"of\": last}}"
    k = r.randrange(1, 60)
    calls = [[list(range(k, k + 2 * size + 1)), 2], [list(range(size)), 1], [list(range(2 * size)), 9], [[], 1], [list(range(size + 1)), 0], [list(range(size)), -3], [[], 5], [list(range(3 * size)), 3]]
    return task("page", f"page(rows, number) gives one page of a list, {size} rows on a page; the first page is number 1. It has faults. Repair it. A number above the last page gives the last page, a number below 1 the first. An empty list has one page, an empty one. \"of\" is how many pages there are.", src, calls, [bad.replace("number * SIZE", "(number - 1) * SIZE")], given=bad)


@case("code", "next_run", 2)
def next_run(r):
    src = ("def next_run(now, times, days):\n    day, clock = now\n    for ahead in range(8):\n        d = (day + ahead) % 7\n        if d in days:\n            for t in sorted(times):\n                if ahead or t > clock:\n                    return [d, t]\n    return None")
    t = lambda: clock(r.randrange(0, 1440, 15))       # noqa: E731
    a, b = sorted({t(), t(), "06:15", "19:45"})[:2]
    calls = [[[r.randrange(0, 5), f"{r.randrange(10, 17)}:{r.choice((10, 25, 40))}"], [f"{r.randrange(17, 22)}:00", "07:30"], sorted(r.sample(range(7), 3))], [[2, b], [b, a], [2]], [[6, "23:59"], [a], [0]], [[3, "00:00"], ["00:00"], [3, 4]], [[1, "10:00"], [], [1]], [[1, "10:00"], ["09:00"], []]] + [[[r.randrange(7), t()], [t() for _ in range(3)], r.sample(range(7), r.randrange(1, 5))] for _ in range(8)]
    return task("next_run", "Write next_run(now, times, days): when does a job run next? now is [weekday, time], weekday 0 to 6 (0 = Monday), time \"HH:MM\" with 24 hours. times: the times of a day at which it runs, in any order. days: the weekdays on which it runs. It gives back [weekday, time]. A run at exactly the present time does not count, the one after it does; that can be the same weekday and time a week later. No times or no days: None.", src, calls,
                [src.replace("t > clock", "t >= clock"), src.replace("range(8)", "range(7)"), src.replace("sorted(times)", "times")], 1)


@case("code", "discount", 2)
def discount(r):
    a, b = r.choice(((5, 20), (10, 25), (10, 50)))
    p, q = r.choice(((5, 12), (10, 20), (8, 15)))
    free = r.choice((80, 100, 150))
    ship = r.choice((490, 590, 750))
    src = (f"def total(items):\n    cents = 0\n    for price, count in items:\n        off = {q} if count >= {b} else {p} if count >= {a} else 0\n        cents += (price * count * (100 - off) + 50) // 100\n    if 0 < cents < {free * 100}:\n        cents += {ship}\n    return cents")
    some = lambda: [[r.randrange(99, 2500), r.choice((1, 2, a - 1, a, b - 1, b, b + 3))] for _ in range(r.randrange(1, 4))]      # noqa: E731
    half = next([c, n] for n in range(a, b) for c in range(101, 900) if c * n * (100 - p) % 100 >= 50)      # its rounding has to show
    calls = [[[[250, a], [999, 1]]], [[half]], [[]], [[[free * 100, 1]]], [[[free * 100 - 1, 1]]], [[[333, a]]], [[[1010, b]]], *[[some()] for _ in range(8)]]
    return task("total", f"Write total(items): the price of an order in cents. items is a list of [price of one piece in cents, count]. From {a} pieces of an item on, that item is {p}% cheaper, from {b} pieces on {q}% (instead of the {p}%). Each item's sum is rounded to whole cents by itself, half a cent goes up. Shipping is {ship} cents; it is free when the items cost {free * 100} cents or more after the discount. An empty order costs 0.", src, calls,
                [src.replace(f">= {b}", f"> {b}"), src.replace(" + 50", ""), src.replace(f"< {free * 100}", f"<= {free * 100}")])


@case("code", "fresh_lists", 2)
def fresh_lists(r):
    """A classic: the list that is made once and shared."""
    top = r.randrange(2, 5)
    src = f"def sort_in(jobs):\n    boxes = {{}}\n    for name, box in jobs:\n        put(name, box, boxes)\n    return {{b: names[-{top}:] for b, names in boxes.items()}}\n\ndef put(name, box, boxes):\n    names = boxes.setdefault(box, [])\n    if name in names:\n        names.remove(name)\n    names.append(name)"
    bad = f"def sort_in(jobs, boxes={{}}):\n    for name, box in jobs:\n        put(name, box, boxes)\n    return {{b: names[:{top}] for b, names in boxes.items()}}\n\ndef put(name, box, boxes):\n    names = boxes.get(box, [])\n    if name in names:\n        names.remove(name)\n    names.append(name)\n    boxes[box] = names"
    x = r.sample(THINGS, 6)
    calls = [[[[x[0], "red"], [x[1], "red"], [x[0], "red"], [x[2], "blue"]]], [[]], [[[x[3], "red"]]], *[[[[r.choice(x), r.choice(("red", "blue", "green"))] for _ in range(12)]] for _ in range(4)]]
    return task("sort_in", f"sort_in(jobs) gets a list of [name, box] and gives back a dictionary box -> the names that were put into it last, at most {top}, the newest at the end. A name that comes again into the same box moves to the end and stands there once. The same call has to give the same result each time, whatever was called before. The program has faults. Repair it.", src, calls, [bad.replace(f"[:{top}]", f"[-{top}:]")], given=bad)


@case("code", "compare_lists", 2)
def compare_lists(r):
    key = r.choice(("id", "code", "number"))
    src = f"def changes(old, new):\n    a, b = {{x[{key!r}]: x for x in old}}, {{x[{key!r}]: x for x in new}}\n    out = {{'added': sorted(k for k in b if k not in a), 'gone': sorted(k for k in a if k not in b), 'changed': {{}}}}\n    for k in a:\n        if k in b:\n            fields = sorted(f for f in {{*a[k], *b[k]}} if a[k].get(f) != b[k].get(f) or (f in a[k]) != (f in b[k]))\n            if fields:\n                out['changed'][str(k)] = fields\n    return out"
    k, (a, b, c) = r.randrange(1, 90), r.sample(THINGS, 3)
    row = lambda n: {key: n, "name": r.choice(THINGS), "count": r.randrange(0, 3), **({"note": r.choice(("", None, "new"))} if r.random() < .6 else {})}      # noqa: E731
    calls = [[[{key: k, "name": a, "count": 2}, {key: k + 1, "name": b, "count": 1}], [{key: k + 1, "name": b, "count": 5}, {key: k + 2, "name": c, "count": 1}]], [[], []], [[{key: 7, "note": None}], [{key: 7}]], *[[[row(n) for n in r.sample(range(8), 5)], [row(n) for n in r.sample(range(8), 5)]] for _ in range(6)]]
    return task("changes", f"Write changes(old, new): two lists of dictionaries are compared, \"{key}\" (a whole number, once in each list) says which belong together. It gives back a dictionary with \"added\" (sorted list of the {key}s that are only in new), \"gone\" (those only in old), and \"changed\": a dictionary from the {key} as text to the sorted names of the fields that differ, only for those where something differs. A field that is there on one side only also differs, even when its value is None.", src, calls,
                [src.replace(" or (f in a[k]) != (f in b[k])", ""), src.replace("{*a[k], *b[k]}", "a[k]")])
