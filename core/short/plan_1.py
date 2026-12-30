"""Short tests for planning, part 1: steps in the right order, only what is needed, money, time and room. Several right orders are accepted: the checker plays the steps through."""
from __future__ import annotations

import itertools

from .bank import Q, case
from .gen import DAYS, FILES, FOODS, LETTERS, NAMES, THINGS, and_, clock, form, lines, many, minutes, n_

ENDS = ("txt", "csv", "json", "html", "pdf", "png", "zip", "db")


def net(r, n: int, extra: int) -> tuple[dict, list[str], str]:
    """Steps that make files out of files. ({letter: {"needs", "gives", "min"}}, files that are there, the goal). The first n are all needed, the others lead nowhere."""
    names = [f"{a}.{r.choice(ENDS)}" for a in r.sample(FILES, min(len(FILES), n + 3))] + [f"{a}_{b}.{r.choice(ENDS)}" for a, b in zip(r.sample(FILES, 8), r.sample(FILES, 8)) if a != b]
    made, raw = names[:n], names[n:n + 3]
    needs = {i: set() for i in range(n)}
    for i in range(n - 1):                            # every file is used by a later step, mostly one of the next
        needs[r.randint(i + 1, min(n - 1, i + 3))].add(made[i])
    for i in range(n):
        if not needs[i] or len(needs[i]) == 1 and r.random() < .35:
            needs[i].add(r.choice(raw))
    steps = [{"needs": sorted(needs[i]), "gives": made[i]} for i in range(n)]
    for name in names[n + 3:n + 3 + extra]:
        steps.append({"needs": sorted(r.sample(made[:-1] + raw, 2)), "gives": name})
    order = r.sample(range(len(steps)), len(steps))
    out = {LETTERS[k]: {**steps[i], "true": i < n, "at": i} for k, i in enumerate(order)}
    return out, sorted({x for s in steps for x in s["needs"]} & set(raw)), made[-1]


def tell(steps: dict) -> str:
    return lines(f"{k}: makes {s['gives']} out of {and_(s['needs'])}" for k, s in steps.items())


def play(order: list[str], steps: dict, there: list[str], goal: str) -> str:
    """"" = it leads to the goal and no step is there for nothing."""
    if len(set(order)) != len(order):
        return "a step is there twice"
    have = set(there)
    for k in order:
        if missing := [x for x in steps[k]["needs"] if x not in have]:
            return f"at step {k} {missing[0]} is not there yet"
        have.add(steps[k]["gives"])
    if goal not in have:
        return f"{goal} is never made"
    spare = [k for k in order if not steps[k]["true"]]
    return f"step {spare[0]} is not needed" if spare else ""


def _steps(r, n: int, extra: int) -> Q:
    steps, there, goal = net(r, n, extra)
    text = f"I want the file {goal}. In the folder there are only: {', '.join(there)}.\nThese steps can be done, one after the other:\n{tell(steps)}\n\nWhich steps, in which order, get me {goal}? Use only steps that are needed for it, each once. A file has to be there before a step can use it."
    good = [k for k, s in sorted(steps.items(), key=lambda x: x[1]["at"]) if s["true"]]
    late = [good[-1], *good[:-1]]
    bad = [{"steps": late}, {"steps": good[1:]}] + ([{"steps": [*good, next(k for k in steps if k not in good)]}] if extra else [])
    return Q(text, lambda a: play(a["steps"], steps, there, goal), {"steps": good}, bad, form(steps=many(sorted(steps))))


@case("plan", "order_small", 1)
def order_small(r):
    return _steps(r, 5, 0)


@case("plan", "order_big", 2)
def order_big(r):
    return _steps(r, 9, 4)


@case("plan", "order_huge", 3)
def order_huge(r):
    return _steps(r, 13, 7)


@case("plan", "two_ways", 2)
def two_ways(r):
    """For each part a quick dear way and a slow cheap one; money and time are both short."""
    while True:
        parts = r.sample(["the poster", "the flyer", "the website", "the menu", "the signs", "the invitation"], 4)
        ways = {p: ((r.randrange(40, 100, 5), r.randrange(1, 4)), (r.randrange(5, 40, 5), r.randrange(4, 10))) for p in parts}
        combos = {c: (sum(ways[p][i][0] for p, i in zip(parts, c)), sum(ways[p][i][1] for p, i in zip(parts, c))) for c in itertools.product((0, 1), repeat=4)}
        money, days = r.randrange(120, 260, 10), r.randrange(10, 24)
        fits = [c for c, (m, d) in combos.items() if m <= money and d <= days]
        if len(fits) == 1 and 1 <= sum(fits[0]) <= 3:
            break
    ids = {f"{'print shop' if i == 0 else 'myself'}, {p}": (p, i) for p in parts for i in (0, 1)}
    text = "I need " + and_(parts) + ". For each of them I can go to the print shop or do it myself:\n" + lines(f"- {p}: print shop {ways[p][0][0]} dollars and {n_(ways[p][0][1], 'day')}; myself {ways[p][1][0]} dollars and {ways[p][1][1]} days" for p in parts)
    text += f"\nEverything is done one after the other, so days and dollars add up. I have {money} dollars and {days} days. Which way for each one? All four have to be done, within the money and within the time."
    keys = {p: p.split()[-1] for p in parts}

    def check(a):
        pick = tuple(0 if a[keys[p]] == "print shop" else 1 for p in parts)
        m, d = combos[pick]
        return "" if pick in fits else f"that takes {m} dollars and {d} days"
    good = {keys[p]: ("print shop", "myself")[i] for p, i in zip(parts, fits[0])}
    return Q(text, check, good, [{**good, k: "myself" if v == "print shop" else "print shop"} for k, v in good.items()], form(**{keys[p]: ["print shop", "myself"] for p in parts}))


def shuffle_play(moves, where: dict, size: dict, room: dict, want: dict, most: int) -> str:
    where = dict(where)
    if len(moves) > most:
        return f"{len(moves)} moves, {most} are allowed"
    for n, m in enumerate(moves, 1):
        if where[m["folder"]] == m["to"]:
            return f"move {n}: {m['folder']} is on {m['to']} already"
        where[m["folder"]] = m["to"]
        if (used := sum(size[f] for f, d in where.items() if d == m["to"])) > room[m["to"]]:
            return f"after move {n} disk {m['to']} would hold {used} GB"
    return "" if all(where[f] == d for f, d in want.items()) else "at the end not every folder is where it should be"


def shuffle_solve(where, size, room, want, most):
    seen, line = {tuple(where.values())}, [(where, [])]
    while line:
        now, did = line.pop(0)
        if all(now[f] == d for f, d in want.items()):
            return did
        if len(did) < most:
            for f, d in itertools.product(now, room):
                then = {**now, f: d}
                if d != now[f] and tuple(then.values()) not in seen and sum(size[x] for x, y in then.items() if y == d) <= room[d]:
                    seen.add(tuple(then.values()))
                    line.append((then, [*did, {"folder": f, "to": d}]))
    return None


@case("plan", "disk_shuffle", 3)
def disk_shuffle(r):
    """Folders change places on nearly full disks: the direct way does not fit."""
    while True:
        names = r.sample(FILES, 5)
        size = {n: r.randrange(10, 65, 5) for n in names}
        where = {n: r.choice("XYZ") for n in names}
        room = {d: sum(size[f] for f in names if where[f] == d) + r.randrange(10, 45, 5) for d in "XYZ"}
        want = {n: r.choice([d for d in "XYZ" if d != where[n]]) for n in r.sample(names, 3)}
        best = shuffle_solve(where, size, room, want, 6)
        if best and len(best) in (4, 5):
            break
    text = "Three disks:\n" + lines(f"- disk {d}: room for {room[d]} GB, on it: {', '.join(f'{f} ({size[f]} GB)' for f in names if where[f] == d) or 'nothing'}" for d in "XYZ")
    text += "\n\nAt the end " + and_(f"{f} has to be on {d}" for f, d in want.items()) + f". The other folders may be anywhere. A move takes one whole folder to another disk, and no disk may ever hold more than it has room for. Do it in at most {len(best)} moves. Which moves, in order?"
    straight = [{"folder": f, "to": d} for f, d in want.items()]
    return Q(text, lambda a: shuffle_play(a["moves"], where, size, room, want, len(best)), {"moves": best}, [{"moves": straight}, {"moves": best[:-1]}], form(moves=many(form(folder=names, to=list("XYZ")))))


@case("plan", "meeting", 2)
def meeting(r):
    while True:
        people = r.sample(NAMES, 4)
        long = r.choice((45, 60, 75, 90))
        busy = {}
        for p in people:
            at, rows = 9 * 60 + r.randrange(0, 60, 15), []
            while at < 16 * 60:
                end = at + r.choice((30, 45, 60, 90))
                rows.append((at, min(end, 17 * 60)))
                at = end + r.choice((60, 75, 90, 120, 150))
            busy[p] = rows
        free = [t for t in range(9 * 60, 17 * 60 - long + 1, 15) if all(t + long <= a or t >= b for rows in busy.values() for a, b in rows)]
        nearly = [t for t in range(9 * 60, 17 * 60 - long + 1, 15) if sum(any(t < b and t + long > a for a, b in rows) for rows in busy.values()) == 1]
        if free and free[0] >= 11 * 60 and nearly and nearly[0] < free[0]:
            break
    text = f"Find the earliest time today for a talk of {long} minutes with {and_(people)}. It has to lie between 09:00 and 17:00, begin at a quarter of an hour (such as 09:15), and nobody may have something else on:\n" + lines(f"- {p}: {', '.join(f'{clock(a)}-{clock(b)}' for a, b in busy[p])}" for p in people)
    text += "\nOne thing may begin the minute another ends. When does the talk begin?"
    return Q(text, lambda a: "" if minutes(a["begins"]) == free[0] else f"{a['begins']}, right is {clock(free[0])}", {"begins": clock(free[0])}, [{"begins": clock(nearly[0])}, {"begins": clock(free[0] + 15)}], form(begins="string"))


def round_trip(order, places, home: int, way: dict, start: int) -> str:
    at, here = start, "home"
    if sorted(order) != sorted(places):
        return "not every place exactly once"
    for p in order:
        opens, closes, stay = places[p]
        at = max(at + way[frozenset((here, p))], opens)
        if at + stay > closes:
            return f"{p} closes at {clock(closes)}, done there at {clock(at + stay)}"
        at, here = at + stay, p
    at += way[frozenset((here, "home"))]
    return "" if at <= home else f"home at {clock(at)}, too late"


@case("plan", "errands", 3)
def errands(r):
    names = ["bank", "post office", "pharmacy", "library", "garage"]
    while True:
        places = {n: ((o := 9 * 60 + r.randrange(0, 240, 30)), o + r.randrange(60, 270, 30), r.choice((10, 15, 20, 30))) for n in names}
        way = {frozenset(x): r.randrange(5, 35, 5) for x in itertools.combinations([*names, "home"], 2)}
        home = r.randrange(13 * 60, 16 * 60, 30)
        fits = [o for o in itertools.permutations(names) if not round_trip(o, places, home, way, 9 * 60)]
        if 1 <= len(fits) <= 3:
            break
    text = "I leave home at 09:00, do five errands and have to be home again by " + clock(home) + ".\n" + lines(f"- {n}: open {clock(a)} to {clock(b)}, takes {s} minutes there" for n, (a, b, s) in places.items())
    text += "\nMinutes on the way:\n" + lines(f"- {' - '.join(sorted(k))}: {v}" for k, v in way.items()) + "\nI may wait at a door until it opens. I have to be finished in each place before it closes. In which order do I go?"
    by_open = tuple(sorted(names, key=lambda n: places[n][0]))
    bad = [{"order": list(o)} for o in (by_open, tuple(reversed(fits[0]))) if o not in fits]
    return Q(text, lambda a: round_trip(a["order"], places, home, way, 9 * 60), {"order": list(fits[0])}, bad, form(order=many(names)))


@case("plan", "changed_wish", 2)
def changed_wish(r):
    """In the middle of a job something falls away and the wish changes."""
    who, day, new = r.choice(NAMES), *r.sample(DAYS[:5], 2)
    thing, count = r.choice(THINGS), r.randrange(3, 9)
    ticket, old = f"ticket_{new.lower()}", f"ticket_{day.lower()}"
    rows = {"book_van": "book a van", ticket: f"buy a train ticket for {new}", old: f"buy a train ticket for {day}", "pack": f"pack the {count} {thing}s", "label": "put an address label on each parcel (they have to be packed before)", "hand_post": "hand the parcels in at the post office (labels have to be on)",
            "load": "load the parcels into the van", "tell": f"tell {who} the day we come (the ticket has to be bought before)", "hotel": "book a hotel room"}
    done = r.random() < .5
    ids = r.sample(list(rows), len(rows))
    text = (f"The plan was: take {count} {thing}s to {who} by van on {day}: book a van, pack, label, load, drive, sleep in a hotel." + (f"\nDone so far: the {count} {thing}s are packed. Nothing else." if done else "\nDone so far: nothing.")
            + f"\nNow I say: \"No van any more, there is none to be had. The {thing}s go by post, packed and with labels, and I come by train on {new} instead of {day} and go home the same evening. {who} has to know the day.\"\n\nThese are the steps there are:\n" + lines(f"- {i}: {rows[i]}" for i in ids) + "\n\nWhich steps are still to be done, in an order that works? Only those that are needed now, and none that is done already.")
    need = [*([] if done else ["pack"]), "label", "hand_post", ticket, "tell"]

    def check(a):
        got = a["steps"]
        if sorted(got) != sorted(need):
            return f"too much: {sorted(set(got) - set(need))}, missing: {sorted(set(need) - set(got))}"
        before = [("pack", "label"), ("label", "hand_post"), (ticket, "tell")]
        return next((f"{b} before {a_}" for a_, b in before if a_ in got and got.index(a_) > got.index(b)), "")
    return Q(text, check, {"steps": need}, [{"steps": [*need, "hotel"]}, {"steps": ["tell", *[x for x in need if x != "tell"]]}, {"steps": ["pack", *need] if done else need[1:]}], form(steps=many(ids)))


@case("plan", "buy_list", 2)
def buy_list(r):
    """What is in the house and what has to be bought, for another number of people than the recipe."""
    items = r.sample(FOODS, 6)
    base, want = r.choice(((4, 10), (4, 14), (6, 15), (2, 9), (6, 21)))
    per = {i: base * r.randrange(10, 60, 5) for i in items}
    need = {i: per[i] * want // base for i in items}
    have = {i: (need[i] + r.choice((0, 20, 50)) if n < 2 else 0 if n == 2 else r.randrange(1, max(2, need[i] // 10)) * 10) for n, i in enumerate(r.sample(items, 6))}
    buy = {i: need[i] - have[i] for i in items if need[i] > have[i]}
    text = f"The recipe is for {base} people: " + ", ".join(f"{per[i]} g {i}" for i in items) + f".\nI cook for {want} people.\nIn the house: " + ", ".join(f"{have[i]} g {i}" for i in sorted(have) if have[i]) + ".\n\nWhat do I have to buy, in grams? Leave out what there is enough of."

    def check(a):
        got = {x["item"]: x["grams"] for x in a["buy"]}
        wrong = [f"{i}: {got.get(i, 0)} instead of {buy.get(i, 0)}" for i in items if got.get(i, 0) != buy.get(i, 0)]
        return wrong[0] if wrong else ""
    good = {"buy": [{"item": i, "grams": g} for i, g in buy.items()]}
    forgot = {"buy": [{"item": i, "grams": need[i]} for i in items]}
    return Q(text, check, good, [forgot, {"buy": good["buy"][1:]}], form(buy=many(form(item=items, grams="integer"))))
