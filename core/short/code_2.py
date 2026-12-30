"""Short tests for coding, part 2: the harder ones, with details in the wording that change the result."""
from __future__ import annotations

from .bank import Q, case
from .code_1 import ours, task
from .gen import FILES, THINGS

WORDS = "a an the old new tiny large quiet river mountain garden window forest letter between sometimes yesterday extraordinarily incomprehensible it is on to by under".split()


@case("code", "wrap", 3)
def wrap(r):
    ind = r.choice((2, 3, 4))
    src = (f"def wrap(text, width):\n    out, line = [], ''\n    for word in text.split():\n        room = lambda: width - ({ind} if out else 0)\n        if line and len(line) + 1 + len(word) <= room():\n            line += ' ' + word\n            continue\n        if line:\n            out.append(' ' * ({ind} if out else 0) + line)\n        while len(word) > room():\n            out_word, word = word[:room() - 1] + '-', word[room() - 1:]\n            out.append(' ' * ({ind} if out else 0) + out_word)\n        line = word\n    if line:\n        out.append(' ' * ({ind} if out else 0) + line)\n    return out")
    text = lambda n: " ".join(r.choice(WORDS) for _ in range(n))      # noqa: E731
    calls = [[f"{r.choice(('the', 'an', 'new', 'old'))} extraordinarily {r.choice(('quiet', 'large'))} {r.choice(('river', 'garden', 'forest', 'window', 'letter'))}", 11], ["", 10], ["one", 10], [text(14), 20], [text(20), 12], [text(12), 9], ["  many   blanks here ", 12], ["incomprehensible", 16], ["incomprehensible", 15], ["it incomprehensible", 8 + ind]]
    return task("wrap", f"Write wrap(text, width): it gives back a list of lines, each at most width characters long. Words are put into a line as long as they fit, with one blank between them. Every line but the first begins with {ind} blanks, and these count too. A word that is longer than a whole line has room for begins on a new line and is cut: as many letters as fit with a \"-\" at the end of the line, the rest goes on in the next line in the same way. A word that fits into a line of its own is never cut. After the last piece of a cut word the next words go on in that line. Any blanks between the words of text count as one. No words: an empty list. width is at least {ind + 5}.", src, calls,
                [src.replace("room() - 1", "room()"), src.replace(f"width - ({ind} if out else 0)", "width")])


@case("code", "split_line", 3)
def split_line(r):
    sep, quote, esc = r.choice((";", ",", "|")), r.choice(("'", '"')), r.choice(("\\", "^"))
    src = f"def fields(line):\n    out, now, inside, was, i = [], '', False, False, 0\n    while i < len(line):\n        c = line[i]\n        if c == {esc!r} and i + 1 < len(line):\n            now += line[i + 1]\n            was = True\n            i += 1\n        elif c == {quote!r}:\n            inside = not inside\n            was = True\n        elif c == {sep!r} and not inside:\n            out.append(now if was else now.strip())\n            now, was = '', False\n        else:\n            now += c\n        i += 1\n    return out + [now if was else now.strip()]"
    q, e, s = quote, esc, sep
    a, b, c = r.sample(FILES, 3)
    calls = [[f"{a}{s}{q}{b}{s} {c}{q}{s}{r.randrange(2, 90)}"], [""], [f"a{s}{s}b"], [f"{q}say {e}{q}hi{e}{q}{q}{s}x"], [f"  a b  {s} c"], [f"a{e}{s}b{s}c"], [f"{q} keep {q}{s}  z"], [f"x{e}{e}{s}y"], [f"{q}{q}{s}{q}{s}{q}"], [f"end{s}"], [f"a{q}b{s}c{q}d{s}e"]]
    return task("fields", f"Write fields(line): one line of a table becomes a list of texts. Fields are separated by {s} . Between two {q} a {s} belongs to the text; the {q} themselves are left out, and they may begin and end in the middle of a field. {e} takes the next character as it is, whatever it is, inside and outside of {q}; the {e} itself is left out. Blanks at the beginning and end of a field are taken away, but not when the field has a {q} or {e} anywhere: then all its blanks stay. An empty line is one empty field.", src, calls,
                [f"import csv\ndef fields(line):\n    return next(csv.reader([line], delimiter={s!r}, quotechar={q!r}, escapechar={e!r}), [''])", src.replace("now if was else now.strip()", "now.strip()"), f"def fields(line):\n    return [x.strip() for x in line.split({s!r})]"])


@case("code", "grid", 3)
def grid(r):
    """A shortest way, with something that makes the plain search wrong: a wall may be broken."""
    k = r.choice((1, 2))
    src = (f"from collections import deque\ndef way(rows):\n    h, w = len(rows), len(rows[0])\n    find = lambda c: next((y, x) for y in range(h) for x in range(w) if rows[y][x] == c)\n    start, goal = find('S'), find('G')\n    seen, line = {{(start, 0)}}, deque([(start, 0, 0)])\n    while line:\n        (y, x), broken, n = line.popleft()\n        if (y, x) == goal:\n            return n\n        for a, b in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):\n            if 0 <= a < h and 0 <= b < w:\n                now = broken + (rows[a][b] == '#')\n                if now <= {k} and ((a, b), now) not in seen:\n                    seen.add(((a, b), now))\n                    line.append(((a, b), now, n + 1))\n    return -1")

    def field(h, w, walls):
        cells = [["#" if r.random() < walls else "." for _ in range(w)] for _ in range(h)]
        cells[0][r.randrange(w)], cells[h - 1][r.randrange(w)] = "S", "G"
        return ["".join(x) for x in cells]
    greedy = src.replace("((a, b), now) not in seen", "(a, b) not in seen").replace("seen.add(((a, b), now))", "seen.add((a, b))")
    while True:                                       # a map on which it matters that a place is reached with fewer walls broken
        trap = [field(7, 7, .5)]
        if ours(src, "way", [trap]) != ours(greedy, "way", [trap]):
            break
    calls = [[field(4, 5, .45)], trap, [["SG"]], [["S" + "#" * (k + 1) + "G"]], [["S" + "#" * k + "G"]], [["S#G", ".#.", "..."]], [["S..#.", "##.#.", "...#.", ".###.", "....G"]], *[[field(7, 7, .5)] for _ in range(6)], *[[field(9, 6, .4)] for _ in range(3)]]
    return task("way", f"Write way(rows): rows is a list of texts of the same length, a map. \"S\" is the start, \"G\" the goal, \".\" is free, \"#\" is a wall. A step goes up, down, left or right. On the whole way at most {k} wall{'s' * (k > 1)} may be stepped on. It gives back the smallest number of steps from S to G, -1 when there is no way.", src, calls,
                [src.replace(f"now <= {k}", "now == 0"), greedy])


@case("code", "reckon", 3)
def reckon(r):
    """An own little arithmetic: eval gives something else."""
    op, what = r.choice((("@", "max(a, b)"), ("&", "min(a, b)"), ("~", "abs(a - b)")))
    said = {"@": "the larger of the two", "&": "the smaller of the two", "~": "the distance between the two, never negative"}[op]
    src = (f"def reckon(text):\n    t = [c for c in __import__('re').findall(r'\\d+|[^\\s\\d]', text)]\n    def atom():\n        x = t.pop(0)\n        if x == '(':\n            v = level(0)\n            t.pop(0)\n            return v\n        return -atom() if x == '-' else int(x)\n    def level(n):\n        if n == 3:\n            return atom()\n        a = level(n + 1)\n        while t and t[0] in ('*', '+-', '{op}')[n]:\n            x, b = t.pop(0), level(n + 1)\n            a = a * b if x == '*' else a + b if x == '+' else a - b if x == '-' else {what}\n        return a\n    return level(0)")
    n = lambda: str(r.randrange(1, 12))              # noqa: E731

    def some(deep):
        a = n() if deep == 0 or r.random() < .3 else f"({some(deep - 1)})"
        for _ in range(r.randrange(1, 4)):
            a += r.choice((" ", "")) + r.choice(("+", "-", "*", op)) + " " + (n() if deep == 0 or r.random() < .6 else f"({some(deep - 1)})")
        return a
    calls = [[f"{r.randrange(2, 9)} * {r.randrange(2, 9)} + {r.randrange(2, 9)} {op} {r.randrange(9, 20)}"], ["7"], ["2+3*4"], ["10-4-3"], [f"8 {op} 3 {op} 5"], ["-(2+3)*2"], [f"5 {op} 2 + 1 * 3"], *[[some(2)] for _ in range(8)]]
    return task("reckon", f"Write reckon(text): it works out an expression with whole numbers, ( ), the signs + - * and {op}, and blanks. a {op} b is {said}. The order is NOT the usual one: {op} is done first, then + and -, and * last of all. Signs of the same strength go from left to right; ( ) as always. A - at the beginning of the text or after ( or after another sign belongs to the number or bracket behind it and is done before everything else.", src, calls,
                [f"def reckon(text):\n    return eval(text.replace('{op}', '*'))", src.replace(f"('*', '+-', '{op}')", f"('+-', '*', '{op}')")])


@case("code", "store_ops", 3)
def store_ops(r):
    """A small store with room for few and a time after which things go."""
    room, life = r.choice((2, 3)), r.choice((10, 20, 60))
    src = (f"def play(steps):\n    box, out = {{}}, []\n    for step in steps:\n        now = step[0]\n        for k in [k for k, (v, t) in box.items() if now - t >= {life}]:\n            del box[k]\n        if step[1] == 'put':\n            _, _, k, v = step\n            box.pop(k, None)\n            if len(box) == {room}:\n                del box[next(iter(box))]\n            box[k] = (v, now)\n        else:\n            k = step[2]\n            out.append(box[k][0] if k in box else None)\n            if k in box:\n                box[k] = box.pop(k)\n    return out")

    def some():
        t, rows = 0, []
        for _ in range(16):
            t += r.choice((0, 1, 2, life // 3, life // 2))
            rows.append([t, "put", r.choice("abcd"), r.randrange(100)] if r.random() < .5 else [t, "get", r.choice("abcd")])
        return [rows]
    names = "abcd"[:room + 1]
    full = [[i, "put", c, i] for i, c in enumerate(names[:room])]
    t, v = r.randrange(0, 50), r.randrange(100)
    calls = [[[[t, "put", "a", v], [t + life - 1, "get", "a"], [t + life, "get", "a"]]], [[*full, [room, "get", "a"], [room, "put", names[-1], 9], [room + 1, "get", "a"], [room + 1, "get", "b"]]], [[*full, [room, "put", "a", 7], [room + 1, "put", names[-1], 9], [room + 2, "get", "a"], [room + 2, "get", "b"]]], [[]], *[some() for _ in range(8)]]
    return task("play", f"Write play(steps): it plays a small store. Each step is [second, \"put\", key, value] or [second, \"get\", key]; the seconds never go down. The store holds at most {room} keys. A value is gone {life} seconds after it was put (put at 0: there at {life - 1}, gone at {life}); a get does not make it live longer, a new put of the same key does. When a new key is put and {room} others are still alive, the key that was used longest ago goes; a put and a get that finds something both count as use. play gives back a list with the result of each get, None when the key is not there.", src, calls,
                [src.replace("            if k in box:\n                box[k] = box.pop(k)\n", ""), src.replace(">=", ">"), src.replace("box[k] = box.pop(k)", "box[k] = (box.pop(k)[0], now)")])


@case("code", "free_names", 2)
def free_names(r):
    a, b = r.sample(FILES, 2)
    src = "def names(wanted, there):\n    used, out = {x.lower() for x in there}, []\n    for w in wanted:\n        dot = w.rfind('.')\n        stem, end = (w[:dot], w[dot:]) if dot > 0 else (w, '')\n        name, n = w, 2\n        while name.lower() in used:\n            name, n = f'{stem} ({n}){end}', n + 1\n        used.add(name.lower())\n        out.append(name)\n    return out"
    calls = [[[f"{a}.txt", f"{a}.txt", b], [f"{a}.txt"]], [[], []], [[f"{a.upper()}.txt"], [f"{a}.txt", f"{a} (2).txt"]], [[".rules", ".rules"], []], [[f"{a}.tar.gz"], [f"{a}.tar.gz"]], [[b, b, b], [f"{b} (3)"]], [[f"{a} (2).txt", f"{a}.txt", f"{a}.txt"], [f"{a}.txt"]]]
    return task("names", "Write names(wanted, there): files are copied into a folder in which the names in there are used already. wanted: the names they should have. It gives back the names they get, in the same order. A name that is used already (large and small letters are the same) gets \" (2)\" in front of its ending, and if that is used too \" (3)\" and so on. The ending is all from the last dot on; a name without a dot, or with its only dot at the beginning, has none. Names given to earlier files of the same call are used too.", src, calls,
                [src.replace("used.add(name.lower())", "pass"), src.replace("dot > 0", "dot >= 0"), src.replace("rfind", "find")], 1)


@case("code", "transfers", 2)
def transfers(r):
    fee, least = r.choice((1, 2, 5)), r.choice((0, -50, -100))
    src = f"def book(start, moves):\n    money, refused = dict(start), []\n    for i, (a, b, n) in enumerate(moves):\n        cost = n + {fee}\n        if n <= 0 or a == b or a not in money or b not in money or money[a] - cost < {least}:\n            refused.append(i)\n            continue\n        money[a] -= cost\n        money[b] += n\n    return [money, refused]"
    who = ["ann", "ben", "cleo"]
    some = lambda: [{w: r.randrange(0, 90, 10) for w in who}, [[r.choice([*who, "dan"]) if r.random() < .15 else r.choice(who), r.choice(who), r.choice((0, 10, 20, 30, 60))] for _ in range(9)]]      # noqa: E731
    x = r.randrange(20, 90)
    calls = [[{"ann": x, "ben": 0}, [["ann", "ben", x - 10], ["ben", "ann", 500]]], [{}, []], [{"ann": 10 + fee + least, "ben": 0}, [["ann", "ben", 10], ["ann", "ben", 1]]], [{"ann": 9 + fee + least, "ben": 5}, [["ann", "ben", 10]]], [{"ann": 50}, [["ann", "ann", 5], ["ann", "zoe", 5], ["zoe", "ann", 5]]], *[some() for _ in range(6)]]
    return task("book", f"Write book(start, moves): start is a dictionary name -> money, moves a list of [from, to, amount], done one after the other. Each move costs the sender {fee} on top of the amount; nobody gets the {fee}. A move is refused, and then changes nothing, when the amount is 0 or less, when sender and receiver are the same, when one of them is not in start, or when the sender would have less than {least} afterwards. It gives back [the money at the end as a dictionary, the list of the places (from 0) of the refused moves]. start itself must stay as it is.", src, calls,
                [src.replace("cost = n + " + str(fee), "cost = n"), src.replace(f"< {least}", f"<= {least}")])


@case("code", "report_fix", 3)
def report_fix(r):
    """A program with two faults; the example shows only one of them."""
    a, b, c = r.sample(THINGS, 3)
    src = "def report(rows):\n    sums = {}\n    for line in rows:\n        name, count, price = [x.strip() for x in line.rsplit(',', 2)]\n        old = sums.get(name, (0, 0.0))\n        sums[name] = (old[0] + int(count), old[1] + int(count) * float(price))\n    order = sorted(sums.items(), key=lambda x: (-x[1][1], x[0]))\n    return [f'{name}: {count} for {money:.2f}' for name, (count, money) in order]"
    bad = "def report(rows):\n    sums = {}\n    for line in rows:\n        name, count, price = [x.strip() for x in line.split(',')]\n        old = sums.get(name, (0, 0.0))\n        sums[name] = (old[0] + int(count), old[1] + float(price))\n    order = sorted(sums.items(), key=lambda x: (x[1][1], x[0]), reverse=True)\n    return [f'{name}: {count} for {money:.2f}' for name, (count, money) in order]"
    calls = [[[f"{a}, 2, 4.50", f"{b}, 1, 20", f"{a}, 3, 4"]], [[]], [[f"{b}, large, 2, 5.25", f"{a}, 1, 3"]], [[f"{x}, 1, 10" for x in sorted((a, b, c))]], [[f"{a},10,0.10", f"{c} , 2 , 0.5"]], [[f"{x}, {r.randrange(1, 9)}, {r.randrange(1, 40)}" for x in (a, b, c, a, b)]]]
    return task("report", "report(rows) gets lines \"name, count, price of one\" and gives back one line for each name: how many and for how much money in all, the most money first, with the same money in the order of the alphabet. A name may have commas in it, count and price never. The program has faults. Repair all of them, not only what the example shows.", src, calls,
                [bad.replace("+ float(price)", "+ int(count) * float(price)"), src.replace("rsplit(',', 2)", "split(',')"), src.replace("(-x[1][1], x[0])", "(x[1][1], x[0]), reverse=True")], given=bad)
