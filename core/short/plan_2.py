"""Short tests for planning, part 2: who does what and when, what fits, what can be done at the same time."""
from __future__ import annotations

import itertools

from .bank import Q, case
from .gen import DAYS, NAMES, THINGS, TOWNS, and_, clock, form, lines, many, minutes
from .plan_1 import net


def _jobs(r, n: int, density: float) -> dict:
    names = r.sample(["sand", "paint", "wire", "test", "clean", "glue", "drill", "pack", "print", "label", "measure", "cut"], n)
    return {name: {"min": r.randrange(10, 70, 5), "after": sorted(x for x in names[max(0, i - 3):i] if r.random() < density)} for i, name in enumerate(names)}


def _say(jobs: dict, order) -> str:
    return lines(f"- {n}: {jobs[n]['min']} minutes" + (f", only after {and_(jobs[n]['after'])}" if jobs[n]["after"] else "") for n in order)


@case("plan", "latest_start", 2)
def latest_start(r):
    """Several things at the same time: the longest chain counts, not the sum."""
    while True:
        jobs = _jobs(r, 7, .5)
        end: dict = {}
        for n, j in jobs.items():
            end[n] = j["min"] + max((end[a] for a in j["after"]), default=0)
        long, total = max(end.values()), sum(j["min"] for j in jobs.values())
        if total - long >= 60 and max(end, key=end.get) != list(jobs)[-1]:
            break
    ready = 17 * 60 + r.randrange(0, 120, 15)
    text = f"There are enough people, so everything that does not have to wait for something else is done at the same time:\n{_say(jobs, r.sample(list(jobs), 7))}\n\nEverything has to be finished at {clock(ready)}. When do we have to begin at the latest?"
    return Q(text, lambda a: "" if minutes(a["begin"]) == ready - long else f"{a['begin']}, right is {clock(ready - long)}", {"begin": clock(ready - long)}, [{"begin": clock(ready - total)}, {"begin": clock(ready - long + 5)}], form(begin="string"))


@case("plan", "rounds", 2)
def rounds(r):
    """What can be done at the same time, as early as possible."""
    steps, there, goal = net(r, 9, 0)
    have, left, want = set(there), dict(steps), []
    while left:
        now = sorted(k for k, s in left.items() if set(s["needs"]) <= have)
        want.append(now)
        have |= {left.pop(k)["gives"] for k in now}
    text = f"There are at the beginning: {', '.join(there)}.\nThese steps have to be done, all of them:\n" + lines(f"{k}: makes {s['gives']} out of {and_(s['needs'])}" for k, s in steps.items()) + "\n\nSteps that do not need each other's files may run in the same round, as many as you like. A file made in a round is there from the next round on. Put every step into the earliest round in which it can run."

    def check(a):
        got = [sorted(x) for x in a["rounds"] if x]
        return "" if got == want else next((f"round {n}: {g} instead of {w}" for n, (g, w) in enumerate(itertools.zip_longest(got, want), 1) if g != w), "")
    one = [[k] for x in want for k in x]
    return Q(text, check, {"rounds": want}, [{"rounds": one}, {"rounds": want[1:]}], form(rounds=many(many(sorted(steps)))))


def two_play(plan, jobs: dict, can: dict, end: int) -> str:
    at = {}
    if sorted(p["job"] for p in plan) != sorted(jobs):
        return "not every job exactly once"
    for p in plan:
        if p["job"] not in can[p["who"]]:
            return f"{p['who']} can not do {p['job']}"
        at[p["job"]] = (p["begins"], p["begins"] + jobs[p["job"]]["min"], p["who"])
    for n, (a, b, who) in at.items():
        if a < 0 or b > end:
            return f"{n} ends after {b} minutes, {end} is the limit"
        if late := [x for x in jobs[n]["after"] if at[x][1] > a]:
            return f"{n} begins before {late[0]} is done"
        if clash := [x for x, (c, d, w) in at.items() if x != n and w == who and c < b and a < d]:
            return f"{who} does {n} and {clash[0]} at the same time"
    return ""


def two_solve(jobs: dict, can: dict) -> list[dict]:
    """The shortest plan for two people: every order that respects "after", every person who can."""
    best, plan = [10 ** 9], []

    def go(did, free, ends):
        if max(free.values()) >= best[0]:
            return
        if len(did) == len(jobs):
            best[0], plan[:] = max(free.values()), did
            return
        for n, j in jobs.items():
            if n not in ends and all(a in ends for a in j["after"]):
                for who in can:
                    if n in can[who]:
                        begin = max([free[who], *(ends[a] for a in j["after"])])
                        go([*did, {"job": n, "who": who, "begins": begin}], {**free, who: begin + j["min"]}, {**ends, n: begin + j["min"]})
    go([], dict.fromkeys(can, 0), {})
    return plan


@case("plan", "two_people", 3)
def two_people(r):
    while True:
        jobs, (a, b) = _jobs(r, 6, .4), r.sample(NAMES, 2)
        for j in jobs.values():
            j["min"] = r.randrange(10, 60, 10)
        only = r.sample(list(jobs), 3)
        can = {a: [n for n in jobs if n != only[0]], b: [n for n in jobs if n not in only[1:]]}
        plan = two_solve(jobs, can)
        end = max(p["begins"] + jobs[p["job"]]["min"] for p in plan)
        total = sum(j["min"] for j in jobs.values())
        if end <= total * .7 and any(j["after"] for j in jobs.values()):
            break
    text = f"{a} and {b} share these jobs. Each person does one thing at a time, a job is not split:\n{_say(jobs, r.sample(list(jobs), 6))}\n{a} can not do: {only[0]}. {b} can not do: {and_(only[1:])}.\n\nEverything has to be finished within {end} minutes. Who does what, and at which minute does each job begin? The first job begins at minute 0."
    row = [{**p, "begins": p["begins"]} for p in plan]
    alone = [{**p, "who": a} for p in plan]
    return Q(text, lambda x: two_play(x["plan"], jobs, can, end), {"plan": row}, [{"plan": alone}, {"plan": [{**p, "begins": 0} for p in row]}, {"plan": row[1:]}], form(plan=many(form(job=sorted(jobs), who=[a, b], begins="integer"))))


@case("plan", "talks", 3)
def talks(r):
    """Five talks, five hours, hints that leave one order."""
    who = r.sample(NAMES, 5)
    true = r.sample(who, 5)
    pos = {n: i for i, n in enumerate(true)}
    hints = {}
    for a, b in itertools.permutations(who, 2):
        if pos[a] + 1 == pos[b]:
            hints[f"{b} speaks right after {a}."] = lambda p, a=a, b=b: p[a] + 1 == p[b]
        elif pos[a] < pos[b]:
            hints[f"{a} speaks some time before {b}, but not right before."] = lambda p, a=a, b=b: p[a] + 1 < p[b]
        if abs(pos[a] - pos[b]) == 2 and a < b:
            hints[f"Exactly one talk lies between {a} and {b}."] = lambda p, a=a, b=b: abs(p[a] - p[b]) == 2
    for a in who:
        if pos[a] not in (0, 4):
            hints[f"{a} is neither first nor last."] = lambda p, a=a: p[a] not in (0, 4)
        if pos[a] != 2:
            hints[f"{a} does not have the middle hour."] = lambda p, a=a: p[a] != 2
    orders = [dict(zip(o, range(5))) for o in itertools.permutations(who)]
    fits = lambda keys: [o for o in orders if all(hints[k](o) for k in keys)]      # noqa: E731
    keys = r.sample(list(hints), len(hints))
    while True:                                       # take away hints until each one is needed
        spare = next((k for k in keys if len(fits([x for x in keys if x != k])) == 1), None)
        if not spare:
            break
        keys.remove(spare)
    text = f"{and_(who)} each give one talk, one after the other. " + " ".join(keys) + " In which order do they speak?"
    swap = [true[1], true[0], *true[2:]]
    return Q(text, lambda a: "" if a["order"] == true else f"{a['order']}, right is {true}", {"order": true}, [{"order": swap}, {"order": true[::-1]}], form(order=many(who)))


@case("plan", "best_use", 3)
def best_use(r):
    """Not everything fits: the most worth in the time there is, and one thing needs another."""
    while True:
        names = r.sample(["the leaking tap", "the squeaking door", "the broken shelf", "the loose handle", "the dark lamp", "the crooked picture", "the torn curtain"], 6)
        jobs = {n: (r.randrange(15, 75, 5), r.randrange(2, 12)) for n in names}
        first, then = r.sample(names, 2)
        time = r.randrange(90, 150, 5)
        sets = [s for k in range(1, 7) for s in itertools.combinations(names, k) if sum(jobs[n][0] for n in s) <= time and not (then in s and first not in s)]
        worth = lambda s: sum(jobs[n][1] for n in s)      # noqa: E731
        top = sorted(sets, key=worth, reverse=True)
        greedy, left = [], time
        for n in sorted(names, key=lambda n: -jobs[n][1]):
            if jobs[n][0] <= left and not (n == then and first not in greedy):
                greedy.append(n)
                left -= jobs[n][0]
        if worth(top[0]) > worth(top[1]) and worth(greedy) < worth(top[0]) and first in top[0]:
            break
    best = list(top[0])
    text = f"I have {time} minutes for repairs and can not do everything. Points say how much each one matters to me:\n" + lines(f"- {n}: {m} minutes, {p} points" for n, (m, p) in jobs.items()) + f"\n{then[0].upper()}{then[1:]} can only be repaired when {first} is repaired too.\n\nWhich ones do I repair to get the most points in {time} minutes? Nothing half done."

    def check(a):
        got = a["repair"]
        if sorted(got) == sorted(best):
            return ""
        used = sum(jobs[n][0] for n in got)
        return f"{used} minutes" if used > time else f"{worth(got)} points, {worth(best)} are possible"
    return Q(text, check, {"repair": best}, [{"repair": greedy}, {"repair": names}], form(repair=many(names)))


@case("plan", "van", 2)
def van(r):
    """Trips with a van: weight, and what may not travel together."""
    while True:
        load = {n: r.randrange(60, 330, 10) for n in (f"{x}s" for x in r.sample(THINGS, 7))}
        most, names = r.choice((400, 450, 500)), list(load)
        apart = [tuple(r.sample(names, 2)) for _ in range(3)]
        ok = lambda s: sum(load[n] for n in s) <= most and not any(a in s and b in s for a, b in apart)      # noqa: E731
        sets = [frozenset(s) for k in range(1, 8) for s in itertools.combinations(names, k) if ok(s)]
        first = lambda left, n: [] if not left else None if not n else next(([s, *rest] for s in sets if min(left) in s and s <= left and (rest := first(left - s, n - 1)) is not None), None)      # noqa: E731
        fewest = next(n for n in range(1, 8) if first(frozenset(names), n) is not None)
        if fewest == 3 and len({frozenset(x) for x in apart}) == 3 and sum(load.values()) > 2.3 * most:
            break
    trips = [sorted(s) for s in first(frozenset(names), 3)]
    text = f"A van takes at most {most} kg a trip. These boxes have to go to {r.choice(TOWNS)}:\n" + lines(f"- {n}: {kg} kg" for n, kg in load.items()) + "\nNot in the same trip: " + "; ".join(f"{a} and {b}" for a, b in apart) + ".\nA box is not opened or split. Do it in three trips. What goes in which trip?"

    def check(a):
        got = [t for t in a["trips"] if t]
        if sorted(x for t in got for x in t) != sorted(names):
            return "not every box exactly once"
        if len(got) > 3:
            return f"{len(got)} trips"
        return next((f"trip with {sum(load[n] for n in t)} kg or with two things that may not go together: {t}" for t in got if not ok(t)), "")
    return Q(text, check, {"trips": trips}, [{"trips": [names[:3], names[3:5], names[5:]]} if not all(map(ok, (names[:3], names[3:5], names[5:]))) else {"trips": [names]}, {"trips": trips[:2]}], form(trips=many(many(names))))


@case("plan", "rota", 3)
def rota(r):
    """Who has the evening duty: days off, nobody two evenings running, a fair share."""
    while True:
        who = r.sample(NAMES, 4)
        off = {p: r.sample(range(7), r.choice((2, 3, 3))) for p in who}
        share = dict(zip(r.sample(who, 4), (2, 2, 2, 1)))
        fits = []

        def go(row):
            if len(row) == 7:
                fits.append(row)
            elif len(fits) < 9:
                for p in who:
                    if len(row) not in off[p] and (not row or row[-1] != p) and row.count(p) < share[p]:
                        go([*row, p])
        go([])
        if 1 <= len(fits) <= 6:
            break
    text = f"One person has the evening duty each day from Monday to Sunday. {and_(f'{p} {share[p]} time' + 's' * (share[p] > 1) for p in who)}. Nobody has it on two evenings running.\nNot possible: " + "; ".join(f"{p} on {and_(DAYS[d] for d in sorted(off[p]))}" for p in who) + ".\n\nWrite a plan: who has the duty on which day?"

    def check(a):
        row = [a[d] for d in DAYS]
        for i, p in enumerate(row):
            if i in off[p]:
                return f"{p} can not on {DAYS[i]}"
            if i and row[i - 1] == p:
                return f"{p} twice running"
        return next((f"{p} {row.count(p)} times instead of {share[p]}" for p in who if row.count(p) != share[p]), "")
    turn = [who[i % 4] for i in range(7)]
    good = dict(zip(DAYS, fits[0]))
    return Q(text, check, good, [x for x in (dict(zip(DAYS, turn)), {**good, "Sunday": good["Saturday"]}) if list(x.values()) not in fits], form(**{d: who for d in DAYS}))
