"""Solvers for the short tests in planning and troubleshooting. Each reads only the QUESTION, like a model, and reckons in another way than the case itself does: so it is shown that the question holds all that is needed, and that the checker takes a right answer."""
import itertools
import re

SOLVE = {}


def solver(name):
    def keep(fn):
        SOLVE[name] = fn
        return fn
    return keep


def mins(t):
    return int(t.split(":")[0]) * 60 + int(t.split(":")[1])


def hhmm(n):
    return f"{n // 60:02d}:{n % 60:02d}"


def split_and(text):
    return [x.strip() for x in re.split(r", | and ", text) if x.strip()]


def files_net(text):
    there = re.search(r"(?:there are only|at the beginning): (.+?)\.\n", text)[1].split(", ")
    return there, {m[1]: (m[2], split_and(m[3])) for m in re.finditer(r"(?m)^([A-Z]): makes (\S+) out of (.+)$", text)}


@solver("plan.order_small")
@solver("plan.order_big")
@solver("plan.order_huge")
def order(text):
    there, steps = files_net(text)
    goal, by = re.search(r"I want the file (\S+)\. ", text)[1], {v[0]: k for k, v in steps.items()}
    out = []

    def make(file):                                   # backwards from the goal
        if file not in there and by[file] not in out:
            for x in steps[by[file]][1]:
                make(x)
            out.append(by[file])
    make(goal)
    return {"steps": out}


@solver("plan.rounds")
def rounds(text):
    there, steps = files_net(text)
    by = {v[0]: k for k, v in steps.items()}
    deep = lambda k: 1 + max((deep(by[x]) for x in steps[k][1] if x not in there), default=0)
    return {"rounds": [[k for k in steps if deep(k) == n] for n in range(1, max(map(deep, steps)) + 1)]}


@solver("plan.two_ways")
def two_ways(text):
    rows = re.findall(r"- the (\w+): print shop (\d+) dollars and (\d+) days?; myself (\d+) dollars and (\d+) days?", text)
    money, days = map(int, re.search(r"I have (\d+) dollars and (\d+) days", text).groups())
    for pick in itertools.product((0, 1), repeat=len(rows)):
        if sum(int(r[1 + 2 * p]) for r, p in zip(rows, pick)) <= money and sum(int(r[2 + 2 * p]) for r, p in zip(rows, pick)) <= days:
            return {r[0]: ("print shop", "myself")[p] for r, p in zip(rows, pick)}


@solver("plan.disk_shuffle")
def disk_shuffle(text):
    room, at, size = {}, {}, {}
    for d, n, on in re.findall(r"- disk (\w): room for (\d+) GB, on it: (.+)", text):
        room[d] = int(n)
        for f, gb in re.findall(r"(\w+) \((\d+) GB\)", on):
            at[f], size[f] = d, int(gb)
    want, most = dict(re.findall(r"(\w+) has to be on (\w)", text)), int(re.search(r"at most (\d+) moves", text)[1])

    def go(now, moves):                               # deeper and deeper, not in rings like the case
        if all(now[f] == d for f, d in want.items()):
            return moves
        if len(moves) == most:
            return None
        for f in now:
            for d in room:
                if d != now[f] and size[f] + sum(size[x] for x in now if now[x] == d) <= room[d] and (got := go({**now, f: d}, [*moves, {"folder": f, "to": d}])):
                    return got
    return {"moves": go(at, [])}


@solver("plan.meeting")
def meeting(text):
    long = int(re.search(r"talk of (\d+) minutes", text)[1])
    busy = [(mins(a), mins(b)) for line in re.findall(r"(?m)^- \w+: (.+)$", text) for a, b in re.findall(r"(\d\d:\d\d)-(\d\d:\d\d)", line)]
    taken = {m for a, b in busy for m in range(a, b)}
    return {"begins": next(hhmm(t) for t in range(540, 1021 - long, 15) if not taken & set(range(t, t + long)))}


@solver("plan.errands")
def errands(text):
    home = mins(re.search(r"home again by (\S+?)\.\n", text)[1])
    place = {n: (mins(a), mins(b), int(s)) for n, a, b, s in re.findall(r"- ([\w ]+): open (\S+) to (\S+), takes (\d+)", text)}
    way = {frozenset((a, b)): int(n) for a, b, n in re.findall(r"(?m)^- ([\w ]+) - ([\w ]+): (\d+)$", text)}
    for order_ in itertools.permutations(place):
        t, here = 540, "home"
        for p in order_:
            t = max(t + way[frozenset((here, p))], place[p][0]) + place[p][2]
            here = p
            if t > place[p][1]:
                break
        else:
            if t + way[frozenset((here, "home"))] <= home:
                return {"order": list(order_)}


@solver("plan.changed_wish")
def changed_wish(text):
    new = re.search(r"by train on (\w+) instead", text)[1].lower()
    return {"steps": ([] if "are packed. Nothing else" in text else ["pack"]) + ["label", "hand_post", f"ticket_{new}", "tell"]}


@solver("plan.buy_list")
def buy_list(text):
    base, want = int(re.search(r"is for (\d+) people", text)[1]), int(re.search(r"cook for (\d+) people", text)[1])
    need, have = ({i: int(g) for g, i in re.findall(r"(\d+) g (\w+)", part)} for part in text.split("In the house:"))
    return {"buy": [{"item": i, "grams": round(g / base * want) - have.get(i, 0)} for i, g in need.items() if g / base * want > have.get(i, 0) + .01]}


def jobs_of(text):
    return {m[1]: (int(m[2]), split_and(m[3]) if m[3] else []) for m in re.finditer(r"(?m)^- (\w+): (\d+) minutes(?:, only after (.+))?$", text)}


@solver("plan.latest_start")
def latest_start(text):
    jobs = jobs_of(text)
    chain = lambda n: jobs[n][0] + max(map(chain, jobs[n][1]), default=0)
    return {"begin": hhmm(mins(re.search(r"finished at (\S+?)\. ", text)[1]) - max(map(chain, jobs)))}


@solver("plan.two_people")
def two_people(text):
    """Minute by minute would be slow; the jobs begin on whole tens, so ten minutes are one step."""
    jobs = jobs_of(text)
    a, b = re.match(r"(\w+) and (\w+) share", text).groups()
    no = {w: split_and(re.search(rf"{w} can not do: (.+?)\.", text)[1]) for w in (a, b)}
    end = int(re.search(r"within (\d+) minutes", text)[1])

    def go(t, free, done, plan):
        if len(plan) == len(jobs):
            return plan
        if t >= end:
            return None
        idle = [w for w in (a, b) if free[w] <= t]
        for w in idle:
            for n, (long, after) in jobs.items():
                if n not in done and n not in no[w] and t + long <= end and all(done.get(x, 999) <= t for x in after):
                    if got := go(t, {**free, w: t + long}, {**done, n: t + long}, [*plan, {"job": n, "who": w, "begins": t}]):
                        return got
        return go(t + 10, free, done, plan) if min(max(free.values()), end) > t else None
    return {"plan": go(0, {a: 0, b: 0}, {}, [])}


@solver("plan.talks")
def talks(text):
    who = split_and(re.match(r"(.+?) each give", text)[1])
    for o in itertools.permutations(who):
        p = {w: i for i, w in enumerate(o)}
        if all(p[b] == p[a] + 1 for b, a in re.findall(r"(\w+) speaks right after (\w+)\.", text)) and all(p[a] + 1 < p[b] for a, b in re.findall(r"(\w+) speaks some time before (\w+), but not", text)) and all(abs(p[a] - p[b]) == 2 for a, b in re.findall(r"between (\w+) and (\w+)\.", text)) \
                and all(0 < p[a] < 4 for a in re.findall(r"(\w+) is neither", text)) and all(p[a] != 2 for a in re.findall(r"(\w+) does not have the middle", text)):
            return {"order": list(o)}


@solver("plan.best_use")
def best_use(text):
    jobs = {n: (int(m), int(p)) for n, m, p in re.findall(r"- (the [\w ]+): (\d+) minutes, (\d+) points", text)}
    time = int(re.search(r"I have (\d+) minutes", text)[1])
    then, first = re.search(r"\n(The [\w ]+) can only be repaired when (the [\w ]+) is repaired", text).groups()
    then = "the" + then[3:]
    sets = [s for n in range(7) for s in itertools.combinations(jobs, n) if sum(jobs[x][0] for x in s) <= time and (then not in s or first in s)]
    return {"repair": list(max(sets, key=lambda s: sum(jobs[x][1] for x in s)))}


@solver("plan.van")
def van(text):
    most = int(re.search(r"at most (\d+) kg", text)[1])
    kg = {n: int(k) for n, k in re.findall(r"- (\w+): (\d+) kg", text)}
    no = [tuple(p.split(" and ")) for p in re.search(r"Not in the same trip: (.+?)\.\n", text)[1].split("; ")]
    for put in itertools.product(range(3), repeat=len(kg)):
        trips = [[n for n, t in zip(kg, put) if t == i] for i in range(3)]
        if all(sum(kg[n] for n in t) <= most and not any(a in t and b in t for a, b in no) for t in trips):
            return {"trips": trips}


@solver("plan.rota")
def rota(text):
    days = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
    share = {w: int(n) for w, n in re.findall(r"(\w+) (\d) times?\b", text)}
    off = {w: split_and(re.search(rf"{w} on ([^;.]+)", text.split("Not possible:")[1])[1]) for w in share}
    for row in itertools.product(share, repeat=7):
        if all(row.count(w) == n for w, n in share.items()) and all(a != b for a, b in zip(row, row[1:])) and not any(d in off[w] for d, w in zip(days, row)):
            return dict(zip(days, row))


# ---------- troubleshooting ----------
@solver("trouble.port_taken")
def port_taken(text):
    port = re.search(r"could not listen on port (\d+)", text)[1]
    return {"cause": "port_used_by_another_program", "process": int(re.search(rf"process (\d+) listens on port {port}", text)[1])}


@solver("trouble.first_domino")
def first_domino(text):
    return {"cause": "disk_full" if re.search(r"has \d+ MB left", text) else "password_changed" if "_db renewed" in text else "table_locked"}


@solver("trouble.two_configs")
def two_configs(text):
    size = int(re.search(r"a video of (\d+) MB", text)[1])
    theirs = int(re.findall(r"max_file_mb = (\d+)", text)[1])
    return {"cause": "max_file_mb", "smallest": size} if theirs < size else None


@solver("trouble.which_change")
@solver("trouble.which_change_open")
def which_change(text):
    made = {p: set() if x == "nothing" else set(x.split(", ")) for p, x in re.findall(r"- (PC\d+): (.+)", text)}
    lost = set(re.search(r"lost on: (.+?)\. All", text)[1].split(", "))
    fits = [k for k in set().union(*made.values()) if {p for p, x in made.items() if k in x} == lost]
    ids = [k.replace(" ", "_") for k in fits]
    return {"cause": ids[0], "between": []} if len(ids) == 1 else {"cause": "cannot_tell", "between": ids}


@solver("trouble.log_ends")
def log_ends(text):
    return {"cause": "cannot_tell", "need": re.search(r"a new file begins \((.+?)\)", text)[1]}


@solver("trouble.two_clocks")
def two_clocks(text):
    n, how = re.search(r"is (\d) hours (ahead of|behind)", text).groups()
    at = mins(re.search(r"moment at (\S+),", text)[1]) - int(n) * 60 * (1 if how == "ahead of" else -1)
    return {"cause": next(j for a, j, b in re.findall(r"(\d\d:\d\d) (\w+) begins\n(\d\d:\d\d) \w+ ends", text) if mins(a) <= at <= mins(b)), "time": hhmm(at)}


@solver("trouble.slow_leak")
def slow_leak(text):
    rows = [x.split() for x in re.findall(r"(?m)^(?:hour|   \d) .+$", text)]
    cols = {c[0]: [int(x) for x in c[1:]] for c in list(zip(*rows))[1:]}
    return {"cause": next(n for n, c in cols.items() if all(b > a for a, b in zip(c, c[1:])) and c[-1] - c[0] > 600)}


@solver("trouble.at_night_only")
def at_night_only(text):
    return {"cause": "drive_letter_not_there" if "has no such letter" in text else "other_python" if "older Python" in text else "folder_not_writable"}


def program(text):
    return [re.sub(r"^ ?\d+  ", "", x) for x in re.findall(r"(?m)^ ?\d+  .*$", text)]


def try_lines(text, ways, calls):
    """Which one line, changed, makes every call give what it should?"""
    code = program(text)
    out = []
    for n, x in enumerate(code, 1):
        for old, new in ways:
            if old in x:
                room = {}
                exec("\n".join([*code[:n - 1], x.replace(old, new, 1), *code[n:], *re.findall(r"(?m)^DATA = .+$", text)]), room)
                try:
                    if all(eval(c, room) == eval(w) for c, w in calls):
                        out.append(n)
                except Exception:
                    pass
    return out


@solver("trouble.bill_line")
def bill_line(text):
    call, want = re.search(r"(?m)^(total\(.+\)) gives .+, it should give (.+)\.$", text).groups()
    off, less = re.search(r"(\d+)% are taken", text)[1], re.search(r"members get (\d+)", text)[1]
    return {"line": try_lines(text, [(" > ", " >= "), (f"+= {less}", f"-= {less}"), ("+= price", "+= count * price"), (f"money - {off}", f"money * {(100 - int(off)) / 100}")], [(call, want)])[0]}


@solver("trouble.stock_line")
def stock_line(text):
    calls = [(c, w or g) for c, g, w in re.findall(r"(?m)^(l\w+\(.+?\)) gives (.+?)(?:, it should give (.+)|, which is right)$", text)]
    return {"line": try_lines(text, [("break", "continue"), ("(day, item", "(int(day), item"), ("= START", "= dict(START)"), (" <= least", " < least")], calls)[0]}


@solver("trouble.settings_line")
def settings_line(text):
    rows = [x.strip() for x in program(text)]
    n, heads = int(re.search(r"number = (\d)", text)[1]), [i for i, x in enumerate(rows) if x.startswith("[")]
    at = next(i for i in range(heads[n], heads[n] + 4) if (m := re.search(r"= (\d+):\d", rows[i])) and int(m[1]) > 23)
    return {"line": at + 1}


@solver("trouble.broken_cable")
def broken_cable(text):
    cables = re.findall(r"(?m)^- (\w+) - (\w+)$", text)
    tests = re.findall(r"- (\w+) reaches (\w+): (yes|no)", text)

    def reach(a, b, net):
        seen = {a}
        for _ in net:
            seen |= {y for c in net for x, y in (c, c[::-1]) if x in seen}
        return b in seen
    return {"cause": next(" - ".join(c) for c in cables if all(reach(a, b, [x for x in cables if x != c]) == (s == "yes") for a, b, s in tests))}


@solver("trouble.which_rule")
def which_rule(text):
    rows = [(set(re.sub(r"on the (\w+)", r"place \1", x).replace("as ", "user ").replace("small file", "file small").replace("large file", "file large").split(", ")), s == "FAILS") for x, s in re.findall(r"(?m)^\d\. (.+): (FAILS|saved)$", text)]
    return {"cause": next(r for r in re.findall(r"(?m)^- (.+)$", text) if all((set(r.split(" and ")) <= x) == f for x, f in rows))}


@solver("trouble.wrong_copy")
def wrong_copy(text):
    has = dict(re.findall(r"- (\S+): \w+\.exe \(version ([\d.]+)\)", text))
    way = re.search(r"machine's list: (.+)", text)[1].split("; ") + re.search(r"user's list: (.+)", text)[1].split("; ")
    first = next(f for f in way if f in has)
    return {"cause": first} if has[first] == re.search(r"version ([\d.]+) starts", text)[1] else None


@solver("trouble.wrong_row")
def wrong_row(text):
    rows = [tuple(map(int, x)) for x in re.findall(r"(?m)^ +(\d+)  \w+ +(\d+) +(\d+) +(\d+)$", text)]
    n, c, p, _a = next(x for x in rows if x[1] * x[2] != x[3])
    return {"line": n, "amount": c * p}


@solver("trouble.two_limits")
def two_limits(text):
    if "Nobody looked at the screen" in text:
        return {"cause": "cannot_tell", "need": "screen"}
    return {"cause": "reader" if "ends at line" in text.split("On the screen")[1] else "printing_part", "need": "nothing"}
