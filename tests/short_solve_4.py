"""Solvers for the short tests in coding: programs of our own, written another way than those in core/short/code_1.py and code_2.py. Numbers and names come out of the question."""
import re

SOLVE = {}


def solver(name):
    return lambda fn: SOLVE.setdefault(name, fn) and fn


def n(rx, text):
    return int(re.search(rx, text)[1])


@solver("code.duration")
def duration(text):
    units = {k: int(v) for k, v in re.findall(r"(\w) = (\d+) minute", text)}
    return f"Here it is:\n```python\ndef to_minutes(text):\n    total, number = 0, ''\n    for c in text.lower():\n        if c.isdigit():\n            number += c\n        elif c != ' ':\n            total += int(number) * {units}[c]\n            number = ''\n    return total\n```\nIt goes through the text once."


@solver("code.ranges")
def ranges(text):
    return f"```python\ndef join(ranges):\n    points = set()\n    for a, b in ranges:\n        a, b = min(a, b), max(a, b)\n        points |= set(range(a, b + 1))\n    out = []\n    for p in sorted(points):\n        if out and p - out[-1][1] <= {n(r'begins at most (\d+) after', text)}:\n            out[-1][1] = p\n        else:\n            out.append([p, p])\n    return out\n```"


@solver("code.places")
def places(text):
    sign = "<" if "the fewest points first" in text else ">"
    return f"```python\ndef places(points):\n    rows = [[1 + sum(q {sign} p for q in points.values()), name, p] for name, p in points.items()]\n    rows.sort()\n    return rows\n```"


@solver("code.pages_fix")
def pages_fix(text):
    return f"```\nSIZE = {n(r'SIZE = (\d+)', text)}\ndef page(rows, number):\n    pages = [rows[i:i + SIZE] for i in range(0, len(rows), SIZE)] or [[]]\n    number = sorted([1, number, len(pages)])[1]\n    return {{'rows': pages[number - 1], 'number': number, 'of': len(pages)}}\n```"


@solver("code.next_run")
def next_run(text):
    return "```python\ndef next_run(now, times, days):\n    m = lambda t: int(t[:2]) * 60 + int(t[3:])\n    here = now[0] * 1440 + m(now[1])\n    runs = [((d * 1440 + m(t) - here - 1) % 10080, d, t) for d in days for t in times]\n    return list(min(runs)[1:]) if runs else None\n```"


@solver("code.discount")
def discount(text):
    a, p, b, q = map(int, re.search(r"From (\d+) pieces .+? is (\d+)% cheaper, from (\d+) pieces on (\d+)%", text).groups())
    ship, free = n(r"Shipping is (\d+)", text), n(r"items cost (\d+) cents", text)
    return f"```python\nfrom decimal import Decimal, ROUND_HALF_UP\ndef total(items):\n    s = 0\n    for price, count in items:\n        off = 0\n        if count >= {a}: off = {p}\n        if count >= {b}: off = {q}\n        s += int((Decimal(price * count) * (100 - off) / 100).quantize(Decimal(1), ROUND_HALF_UP))\n    return s if not items or s >= {free} else s + {ship}\n```"


@solver("code.fresh_lists")
def fresh_lists(text):
    return f"```python\ndef sort_in(jobs):\n    out = {{}}\n    for name, box in jobs:\n        out[box] = [x for x in out.get(box, []) if x != name] + [name]\n    return {{b: x[-{n(r'at most (\d+), the newest', text)}:] for b, x in out.items()}}\n```"


@solver("code.compare_lists")
def compare_lists(text):
    k = re.search(r'compared, "(\w+)"', text)[1]
    return f"```python\ndef changes(old, new):\n    a = {{x['{k}']: x for x in old}}\n    b = {{x['{k}']: x for x in new}}\n    no = object()\n    diff = {{str(i): sorted({{f for f in list(a[i]) + list(b[i]) if a[i].get(f, no) != b[i].get(f, no)}}) for i in a.keys() & b.keys()}}\n    return {{'added': sorted(b.keys() - a.keys()), 'gone': sorted(a.keys() - b.keys()), 'changed': {{i: f for i, f in diff.items() if f}}}}\n```"


@solver("code.wrap")
def wrap(text):
    k = n(r"but the first begins with (\d+) blanks", text)
    return f"```python\ndef wrap(text, width):\n    lines = ['']\n    def room():\n        return width - (0 if len(lines) == 1 else {k})\n    for word in text.split():\n        if lines[-1] and len(lines[-1]) + 1 + len(word) <= room():\n            lines[-1] += ' ' + word\n            continue\n        if lines[-1]:\n            lines.append('')\n        while len(word) > room():\n            cut = room() - 1\n            lines[-1] = word[:cut] + '-'\n            word = word[cut:]\n            lines.append('')\n        lines[-1] = word\n    if lines == ['']:\n        return []\n    return [lines[0]] + [' ' * {k} + x for x in lines[1:]]\n```"


@solver("code.split_line")
def split_line(text):
    sep, q, esc = re.search(r"separated by (.) \. Between two (.) ", text)[1], re.search(r"Between two (.) ", text)[1], re.search(r"(?m)left out, and they may .+? field\. (.) takes the next", text)[1]
    return f"```python\ndef fields(line):\n    out, chars, inside, special = [], [], False, False\n    it = iter(line)\n    def close():\n        x = ''.join(chars)\n        out.append(x if special else x.strip())\n        chars.clear()\n    for c in it:\n        if c == {esc!r}:\n            special = True\n            chars.append(next(it, c))\n        elif c == {q!r}:\n            inside, special = not inside, True\n        elif c == {sep!r} and not inside:\n            close()\n            special = False\n        else:\n            chars.append(c)\n    close()\n    return out\n```"


@solver("code.grid")
def grid(text):
    k = n(r"at most (\d) walls? may", text)
    return f"```python\nimport heapq\ndef way(rows):\n    cells = {{(y, x): c for y, r in enumerate(rows) for x, c in enumerate(r)}}\n    s = next(p for p, c in cells.items() if c == 'S')\n    best, line = {{}}, [(0, 0, s)]\n    while line:\n        n, w, p = heapq.heappop(line)\n        if cells.get(p) == 'G':\n            return n\n        if best.get(p, 99) <= w:\n            continue\n        best[p] = w\n        for d in ((0, 1), (1, 0), (0, -1), (-1, 0)):\n            q = (p[0] + d[0], p[1] + d[1])\n            if q in cells and w + (cells[q] == '#') <= {k}:\n                heapq.heappush(line, (n + 1, w + (cells[q] == '#'), q))\n    return -1\n```"


@solver("code.reckon")
def reckon(text):
    op = re.search(r"the signs \+ - \* and (.),", text)[1]
    what = "max(a, b)" if "the larger" in text else "min(a, b)" if "the smaller" in text else "abs(a - b)"
    return f"```python\nimport re\nclass N:\n    def __init__(self, v): self.v = v\n    def __mul__(self, o):\n        a, b = self.v, o.v\n        return N({what})\n    def __add__(self, o): return N(self.v + o.v)\n    def __sub__(self, o): return N(self.v - o.v)\n    def __and__(self, o): return N(self.v * o.v)\n    def __neg__(self): return N(-self.v)\ndef reckon(text):\n    text = text.replace('*', '\\x00').replace({op!r}, '*').replace('\\x00', '&')\n    return eval(re.sub(r'(\\d+)', r'N(\\1)', text.strip())).v\n```"


@solver("code.store_ops")
def store_ops(text):
    room, life = n(r"holds at most (\d+) keys", text), n(r"is gone (\d+) seconds after", text)
    return f"```python\ndef play(steps):\n    value, put, used, out = {{}}, {{}}, {{}}, []\n    for i, (t, what, k, *v) in enumerate(steps):\n        alive = [x for x in value if t - put[x] < {life}]\n        value = {{x: value[x] for x in alive}}\n        if what == 'get':\n            out.append(value.get(k))\n            if k in value:\n                used[k] = i\n        else:\n            if k not in value and len(value) >= {room}:\n                del value[min(value, key=used.get)]\n            value[k], put[k], used[k] = v[0], t, i\n    return out\n```"


@solver("code.free_names")
def free_names(text):
    return "```python\nimport itertools, os\ndef names(wanted, there):\n    used, out = [x.lower() for x in there], []\n    for w in wanted:\n        stem, end = os.path.splitext(w)\n        for i in itertools.count(1):\n            name = w if i == 1 else f'{stem} ({i}){end}'\n            if name.lower() not in used:\n                break\n        used.append(name.lower())\n        out.append(name)\n    return out\n```"


@solver("code.transfers")
def transfers(text):
    fee, least = n(r"costs the sender (\d+) on top", text), n(r"have less than (-?\d+) afterwards", text)
    return f"```python\ndef book(start, moves):\n    m = {{**start}}\n    no = []\n    for i in range(len(moves)):\n        a, b, x = moves[i]\n        ok = x > 0 and a != b and a in m and b in m and m[a] - x - {fee} >= {least}\n        if ok:\n            m[a], m[b] = m[a] - x - {fee}, m[b] + x\n        else:\n            no.append(i)\n    return (m, no)\n```"


@solver("code.report_fix")
def report_fix(text):
    return "```python\nfrom collections import defaultdict\ndef report(rows):\n    count, money = defaultdict(int), defaultdict(float)\n    for line in rows:\n        *name, n, price = line.split(',')\n        name = ','.join(name).strip()\n        count[name] += int(n)\n        money[name] += int(n) * float(price)\n    names = sorted(sorted(count), key=lambda x: money[x], reverse=True)\n    return ['%s: %d for %.2f' % (x, count[x], money[x]) for x in names]\n```"
