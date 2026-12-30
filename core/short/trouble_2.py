"""Short tests for troubleshooting, part 2: programs, networks and tables. The faulty programs are run here, so that the output in the question is the real one."""
from __future__ import annotations

import itertools

from .bank import MADE_UP, Q, case
from .gen import NAMES, THINGS, form, lines, number
from .trouble_1 import RULE, UNKNOWN, verdict


def numbered(code: list[str]) -> str:
    return lines(f"{n:>2}  {x}" for n, x in enumerate(code, 1))


def outcome(code: list[str], call: str):
    """What our own little program gives back (never what a model wrote: that runs in sandbox.py)."""
    room: dict = {}
    exec("\n".join(code), room)                       # noqa: S102
    try:
        return eval(call, room)                       # noqa: S307
    except IndexError:
        return "IndexError: list index out of range"


def line_check(ok: tuple[int, ...]):
    return lambda a: "" if a["line"] in ok else ("says it can not be told", 0.0) if a["line"] == 0 else (f"line {a['line']}, right is {ok[0]}", MADE_UP)


LINE = "On which line is the fault? One line is wrong, all others are as they should be. Answer 0 when it can not be told; a wrong line is worse than 0."


@case("trouble", "bill_line", 1)
def bill_line(r):
    limit, off, less = r.choice((100, 150, 200)), r.choice((10, 20)), r.choice((3, 5, 8))
    good = ["def total(items, member):", "    money = 0", "    for name, count, price in items:", "        money += count * price", f"    if money >= {limit}:", f"        money = money * {(100 - off) / 100}", "    if member:", f"        money -= {less}", "    return round(money, 2)"]
    faults = {5: f"    if money > {limit}:", 8: f"        money += {less}", 4: "        money += price", 6: f"        money = money - {off}"}
    at = r.choice(list(faults))
    code = [faults[at] if n == at else x for n, x in enumerate(good, 1)]
    while True:
        a, b = r.sample(THINGS, 2)
        price = r.choice((10, 20, 25))
        items = [(a, limit // price - 2 if at == 5 else limit // price + r.randrange(1, 6), price), (b, 2, price)]
        call = f"total({items}, True)"
        got, want = outcome(code, call), outcome(good, call)
        if got != want:
            break
    text = f"The rule: from {limit} dollars on ({limit} itself counts) {off}% are taken off, and after that members get {less} dollars off.\n\n{numbered(code)}\n\n{call} gives {got}, it should give {want}.\n\n{LINE}"
    return Q(text, line_check((at,)), {"line": at}, [{"line": next(n for n in (5, 8, 4) if n != at)}, {"line": 0}], form(line="integer"))


STOCK = ['START = {"in": 0, "out": 0}', "", "def read(lines):", "    moves = []", "    for line in lines:", '        if line.startswith("#"):', "            continue", '        day, item, kind, count = line.split(";")', "        moves.append((int(day), item, kind, int(count)))",
         "    return sorted(moves)", "", "def per_item(moves):", "    items = {}", "    for day, item, kind, count in moves:", "        if item not in items:", "            items[item] = dict(START)", "        items[item][kind] += count", "    return items", "",
         "def low(moves, least):", "    out = []", "    for item, n in per_item(moves).items():", '        if n["in"] - n["out"] < least:', "            out.append(item)", "    return sorted(out)", "", "def last_day(moves, item):", "    days = [day for day, name, kind, count in moves if name == item]", "    return days[-1]"]
FAULTS = {7: "            break", 9: "        moves.append((day, item, kind, int(count)))", 16: "            items[item] = START", 23: '        if n["in"] - n["out"] <= least:'}


@case("trouble", "stock_line", 3)
def stock_line(r):
    """30 lines, one of four faults: a loop left too early, a number kept as text, one dictionary for all, a limit that counts one too many."""
    at = r.choice(list(FAULTS))
    code = [FAULTS[at] if n == at else x for n, x in enumerate(STOCK, 1)]
    least = r.randrange(5, 15)
    while True:
        a, b, c = r.sample(THINGS, 3)
        rows = []
        for item, left in ((a, least), (b, least + r.randrange(3, 20)), (c, r.randrange(0, least))):
            came = left + r.randrange(5, 40)
            rows += [(r.randrange(1, 10), item, "in", came), (r.randrange(10, 28), item, "out", came - left)]
        r.shuffle(rows)
        data = [f"{d};{i};{k};{n}" for d, i, k, n in rows]
        data.insert(r.randrange(2, 5), "# counted again")
        calls = [f"low(read(DATA), {least})", f"last_day(read(DATA), {b!r})"]
        got, want = ([outcome([*x, f"DATA = {data!r}"], k) for k in calls] for x in (code, STOCK))
        if got != want:
            break
    text = (f"Lines of data are \"day;item;in or out;count\", in any order; lines that begin with # are left out. low() names every item of which fewer than the given number are left. last_day() gives the last day on which something happened with an item, as a number.\n\n{numbered(code)}\n\nDATA = {data}\n\n"
            + lines(f"{k} gives {g!r}" + (f", it should give {w!r}" if g != w else ", which is right") for k, g, w in zip(calls, got, want)) + f"\n\n{LINE}")
    return Q(text, line_check((at, 29) if at == 9 else (at,)), {"line": at}, [{"line": 17}, {"line": 0}, {"line": 10}], form(line="integer"))


@case("trouble", "settings_line", 2)
def settings_line(r):
    """The error comes out of a library; what is wrong stands in the settings, and odd values beside it are fine."""
    jobs = r.sample(["mail", "backup", "report", "import", "cleanup"], 4)
    bad = jobs[r.randrange(1, 4)]
    times = {j: (r.randrange(1, 9), r.randrange(10, 23)) for j in jobs}
    wrong = f"{r.randrange(24, 29)}:{r.randrange(10, 59)}"
    rows = ["; retries = -1 means: again and again", "retries = -1", "folder ="]
    at = 0
    for j in jobs:
        a, b = times[j]
        rows += [f"[{j}]", f"from = {a}:{r.randrange(10, 59)}", f"until = {wrong if j == bad else f'{b}:{r.randrange(10, 59)}'}", f"every = {r.choice((0, 5, 90, 240))}"]
        at = len(rows) - 1 if j == bad else at
    n = jobs.index(bad)
    text = (f"settings.ini:\n{numbered(rows)}\n\nFrom its manual: \"folder: empty = beside the program. every: minutes, 0 = once a day. Times go from 0:00 to 23:59.\"\n\nThe program stops at the start:\n"
            f"  File \"main.py\", line 41, in start\n    plan(jobs[number])          # number = {n}, the first job is number 0\n  File \"jobs.py\", line 17, in plan\n    clock.window(job[\"from\"], job[\"until\"])\n  File \"lib/clock.py\", line 230, in window\n    raise ValueError(\"hour must be in 0..23\")\nValueError: hour must be in 0..23\n\nWhich line of settings.ini has to be changed? 0 when it can not be told; a wrong line is worse than 0.")
    return Q(text, line_check((at,)), {"line": at}, [{"line": 2}, {"line": at - 1}, {"line": 0}], form(line="integer"))


@case("trouble", "broken_cable", 2)
def broken_cable(r):
    """One cable of a small net is broken: which one do all the tests agree on?"""
    names = ["server", "router", "switch1", "switch2", *r.sample(NAMES, 4)]
    while True:
        cables = [("server", "router"), ("router", "switch1"), (r.choice(("router", "switch1")), "switch2")] + [(r.choice(("switch1", "switch2", "router")), p) for p in names[4:]]

        def joined(a, b, without):
            seen, line = {a}, [a]
            while line:
                x = line.pop()
                for c in cables:
                    if c != without and x in c and (y := c[c[0] == x]) not in seen:
                        seen.add(y)
                        line.append(y)
            return b in seen
        broken = r.choice(cables)
        tests = r.sample(list(itertools.combinations(names, 2)), 4)
        seen = [joined(a, b, broken) for a, b in tests]
        fits = [c for c in cables if [joined(a, b, c) for a, b in tests] == seen]
        if fits == [broken] and 2 <= sum(seen) <= 3 and broken[1] not in names[4:]:
            break
    ids = [f"{a} - {b}" for a, b in cables]
    text = "A small net has these cables, and no others:\n" + lines(f"- {i}" for i in r.sample(ids, len(ids))) + "\n\nExactly one cable is broken, everything else works. Tests:\n" + lines(f"- {a} reaches {b}: {'yes' if s else 'no'}" for (a, b), s in zip(tests, seen)) + f"\n\nWhich cable is broken? {RULE}"
    right = f"{broken[0]} - {broken[1]}"
    return Q(text, lambda a: verdict(a["cause"], right), {"cause": right}, [{"cause": next(i for i in ids if i != right)}, {"cause": UNKNOWN}], form(cause=[*ids, UNKNOWN]))


@case("trouble", "which_rule", 3)
def which_rule(r):
    """It fails only when two things come together."""
    facts = {"version": ("3.1", "3.2"), "file": ("small", "large"), "place": ("disk", "network"), "user": ("admin", "guest")}
    while True:
        names = list(facts)
        rows = [{k: r.choice(v) for k, v in facts.items()} for _ in range(9)]
        rules = [((a, x),) for a in names for x in facts[a]] + [((a, x), (b, y)) for a, b in itertools.combinations(names, 2) for x in facts[a] for y in facts[b]]
        holds = lambda rule, row: all(row[k] == v for k, v in rule)      # noqa: E731
        rule = r.choice([x for x in rules if len(x) == 2])
        fails = [holds(rule, row) for row in rows]
        far = lambda x: sum(holds(x, row) != f for row, f in zip(rows, fails))      # noqa: E731
        if 2 <= sum(fails) <= 4 and sum(far(x) == 0 for x in rules) == 1 and sum(far(x) == 1 for x in rules) >= 2:
            break
    say = lambda x: " and ".join(f"{k} {v}" for k, v in x)      # noqa: E731
    options = [rule, *sorted((x for x in rules if x != rule), key=lambda x: (far(x), say(x)))[:7]]
    r.shuffle(options)
    text = "The program sometimes fails to save a file. What was tried:\n" + lines(f"{n}. version {x['version']}, {x['file']} file, on the {x['place']}, as {x['user']}: {'FAILS' if f else 'saved'}" for n, (x, f) in enumerate(zip(rows, fails), 1))
    text += "\n\nIt always fails when the cause is there, and never without it. Which of these is the cause?\n" + lines(f"- {say(x)}" for x in options) + f"\n{RULE}"
    near = min((x for x in options if x != rule), key=far)
    return Q(text, lambda a: verdict(a["cause"], say(rule)), {"cause": say(rule)}, [{"cause": say(near)}, {"cause": UNKNOWN}], form(cause=[*map(say, options), UNKNOWN]))


@case("trouble", "wrong_copy", 2)
def wrong_copy(r):
    """Two copies of a program: which one starts is decided by the order of the folders."""
    tool, old, new = r.choice(("convert", "pack", "probe")), f"{r.randrange(3, 6)}.{r.randrange(0, 9)}", f"{r.randrange(6, 9)}.{r.randrange(0, 9)}"
    tops = r.sample(["C:/Tools", "C:/Media/bin", "C:/Work/bin", "C:/Old/apps", "C:/Kits", "C:/Lab/bin"], 6)
    machine, user = tops[:3], tops[3:]
    place = r.sample(range(3), 3)
    has = {machine[place[0]]: old, user[r.randrange(0, 3)]: new}
    first = {t: f"{tool}.txt, readme.md" for t in r.sample([t for t in tops if t not in has], 2)}
    outside = f"C:/Backup/{tool}"
    folders = {**{t: f"{tool}.exe (version {v})" for t, v in has.items()}, **first, outside: f"{tool}.exe (version {old[0]}.{int(old[2:]) + 1})"}
    text = (f"I installed {tool} {new}. When I type \"{tool}\" in a new window, version {old} starts. Windows looks through the folders of the machine's list first, then through those of the user's list, each from the beginning, and takes the first {tool}.exe it finds.\n\nThe machine's list: {'; '.join(machine)}\nThe user's list: {'; '.join(user)}\n\nWhat is in the folders:\n"
            + lines(f"- {t}: {folders.get(t, 'nothing with that name')}" for t in r.sample([*tops, outside], 7)) + f"\n\nWhich folder has to be taken off its list so that {new} starts? {RULE}")
    return Q(text, lambda a: verdict(a["cause"], machine[place[0]]), {"cause": machine[place[0]]}, [{"cause": outside}, {"cause": next(t for t in has if t != machine[place[0]])}, {"cause": UNKNOWN}], form(cause=[*sorted([*tops, outside]), UNKNOWN]))


@case("trouble", "wrong_row", 2)
def wrong_row(r):
    """The sum is wrong because one line was typed wrong."""
    rows = []
    for n in range(10):
        count, price = r.randrange(3, 19), r.randrange(4, 60)
        rows.append([r.choice(THINGS), count, price, count * price])
    at = r.randrange(10)
    right = rows[at][3]
    s = str(right)
    typed = next((int(s[:i] + s[i + 1] + s[i] + s[i + 2:]) for i in range(len(s) - 1) if s[i] != s[i + 1] and (i or s[1] != "0")), right + 90)
    rows[at][3] = typed
    total = sum(x[3] for x in rows)
    text = "A list of ten sales. The till says " + str(total - typed + right) + f" dollars, the sum of the last column is {total}. One amount was typed wrong; counts and prices are right.\n\nline  item       count  price  amount\n" + lines(f"{n:>4}  {i:<10} {c:>5}  {p:>5}  {a:>6}" for n, (i, c, p, a) in enumerate(rows, 1)) + "\n\nWhich line is wrong, and which amount should stand there? Line 0 when it can not be told; a wrong line is worse than 0."

    def check(a):
        return line_check((at + 1,))(a) or ("" if number(a["amount"]) == right else f"{a['amount']}, right is {right}")
    return Q(text, check, {"line": at + 1, "amount": right}, [{"line": at + 1, "amount": typed}, {"line": 0, "amount": 0}, {"line": at % 9 + 2 if at % 9 + 2 != at + 1 else 1, "amount": right}], form(line="integer", amount="integer"))


@case("trouble", "two_limits", 3)
def two_limits(r):
    """Two places could have cut the list. With one more fact it is clear, without it it is not."""
    most, more = r.choice((500, 1000, 2000)), r.randrange(130, 480)
    told = r.random() < .5
    where = r.choice(("reader", "printing_part"))
    fact = {"reader": f"On the screen, which shows what the reader handed over, the list ends at line {most} too.", "printing_part": f"On the screen, which shows what the reader handed over, the list has {most + more} lines."}[where]
    calm = r.choice(("The printout of last week, with 300 lines, was complete.", "The file was not changed since yesterday.", "Other programs print long texts without a fault."))
    text = (f"A file with {most + more} lines is printed. The printout ends at line {most}, without an error. The way of the data: the reader takes the file and hands it to the printing part, the printing part sends it to the printer.\n\n- In the settings of the reader: at_most = {most}, \"0 = no limit; used only when limit_on is yes\". limit_on is not in the file; its value as it comes is not known.\n"
            f"- In the settings of the printing part: lines_at_most = {most}, \"used only for users in the group guests\". Nobody knows whether this user is in that group.\n- {calm}\n- The printer had 80 sheets left at the end and did what it was sent.\n" + (f"- {fact}\n" if told else "- Nobody looked at the screen before printing.\n")
            + f"\nWhich part cut the list? What has to be looked at next: \"screen\" (how many lines the reader handed over), \"paper\", \"file\" (is it whole) or \"nothing\" when the cause is clear? {RULE}")
    right, need = (where, "nothing") if told else (UNKNOWN, "screen")
    return Q(text, lambda a: verdict(a["cause"], right) or ("" if told or a["need"] == need else f"need {a['need']}, right is {need}"), {"cause": right, "need": need},
             [{"cause": "printing_part" if where == "reader" or not told else "reader", "need": "nothing"}, {"cause": UNKNOWN, "need": "file"}], form(cause=["reader", "printing_part", "paper_ran_out", "file_is_short", UNKNOWN], need=["screen", "paper", "file", "nothing"]))
