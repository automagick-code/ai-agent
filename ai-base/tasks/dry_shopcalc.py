"""The pretend old program shopcalc.exe in Python, so any arguments get a true answer: main(args) -> (what it prints, exit code).
Must do the same as the rough C in tasks/dry_rough.py: the test compares them when a C compiler is there. Imports nothing of the app (tasks/dry_safe.py loads it alone)."""
from __future__ import annotations

import re

LEVELS = {"gold": 1000, "silver": 500, "bronze": 250}
TAXES = {"ca": 725, "ny": 400, "tx": 625, "de": 1900, "uk": 2000}
PARTS = {"price", "receipt", "ship", "split", "change", "points"}


def low(s: str) -> str:
    return re.sub("[A-Z]", lambda m: m[0].lower(), s)       # only A to Z, as the old one does


def digits(s: str) -> str:
    return re.match(r"[ \t]*([0-9]*)", s)[1]


def uint(s: str) -> int:
    return min(int(digits(s)[:4000].lstrip("0")[:9] or 0), 1000000) if digits(s) else -1


def money(s: str) -> int:
    m = re.match(r"[ \t]*[0-9]+(?:\.([0-9]{1,2}))?", s)
    return uint(s) * 100 + int((m[1] or "0").ljust(2, "0")) if m else -1


def width(s: str) -> int:
    """The peculiar one: it counts in 16 bits, so big numbers go round and can come out negative."""
    v = 0
    for c in digits(s):
        v = (v * 10 + int(c) + 32768) % 65536 - 32768
    return min(max(v, 24), 60) & ~1


def part(a: int, b: int) -> int:
    return (a + b // 2) // b


def less(c: int, bp: int) -> int:
    return c - part(c * bp, 10000)


def goods(price: int, qty: int) -> int:
    return less(price * min(qty, 10000), 1000 if qty > 99 else 750 if qty > 49 else 300 if qty > 9 else 0)


def show(c: int) -> str:
    return f"{'-' if c < 0 else ''}{abs(c) // 100:,}.{abs(c) % 100:02d}"


def row(label: str, c: int, w: int) -> str:
    return label[:w - 12].ljust(w - 12) + show(c).rjust(12)


def centre(s: str, w: int) -> str:
    return " " * max(0, (w - len(s)) // 2) + s


def check(s: str) -> int:
    v = 17
    for c in s:
        v = (v * 31 + ord(c)) % 9973
    return v


def off(code: str, c: int) -> int:
    code = low(code)
    return (1000 if c > 4999 else 0) if code == "tenoff" else min(part(c, 2), 2500) if code == "halfup" else 700 if code == "lucky7" and c > 699 and c % 7 == 0 else 0


def do_price(a: list[str]) -> tuple[list[str], int]:
    a = a[:6]
    p, q = money(a[0]) if a else -1, uint(a[1]) if len(a) > 1 else -1
    if p < 0 or q < 0:
        return ["error: price needs a price and a quantity"], 2
    net = goods(p, q)
    if len(a) > 2:
        net = less(net, LEVELS.get(low(a[2]), 0))
    if len(a) > 5:
        net = less(net, max(min(money(a[5]), 10000), 0))
    if len(a) > 4:
        net -= off(a[4], net)
    tax = part(net * (TAXES.get(low(a[3]), 0) if len(a) > 3 else 0), 10000)
    return [row("net", net, 28), row("tax", tax, 28), row("total", net + tax, 28)], 0


def do_ship(a: list[str]) -> tuple[list[str], int]:
    g, z = uint(a[0]) if a else -1, uint(a[1]) if len(a) > 1 else -1
    if g < 0 or z < 1:
        return ["error: ship needs grams and a zone"], 2
    if len(a) > 4:
        x, y, h = (max(uint(s), 0) for s in a[2:5])
        g = max(g, min(x * y * h // 5, 1000000))
    n, cost = min(z, 4), {1: 450, 2: 790, 3: 1490}.get(z, 2490)
    cost += max((g + 499) // 500 - 1, 0) * 120 * n + (1500 if g > 20000 else 0)
    return [f"{g} g zone {z}: {show(cost)}"], 0


def do_split(a: list[str]) -> tuple[list[str], int]:
    c, n = money(a[0]) if a else -1, uint(a[1]) if len(a) > 1 else -1
    if c < 0 or n < 1:
        return ["error: split needs an amount and a number of people"], 2
    each, rest = divmod(c, n)
    return ([f"{rest} pay {show(each + 1)}"] if rest else []) + [f"{n - rest} pay {show(each)}"], 0


def do_change(a: list[str]) -> tuple[list[str], int]:
    c, given = money(a[0]) if a else -1, money(a[1]) if len(a) > 1 else -1
    if c < 0 or given < 0:
        return ["error: change needs the price and the money given"], 2
    if given < c:
        return [f"short by {show(c - given)}"], 0
    out, rest = [f"change {show(given - c)}"], given - c
    for coin in (2000, 1000, 500, 100, 25, 10, 5, 1):
        n, rest = divmod(rest, coin)
        out += [f"{n} x {show(coin)}"] if n else []
    return out, 0


def do_points(a: list[str]) -> tuple[list[str], int]:
    c = money(a[0]) if a else -1
    if c < 0:
        return ["error: points needs an amount"], 2
    return [f"{c // 100 * {'gold': 3, 'silver': 2}.get(low(a[1]) if len(a) > 1 else '', 1) + (50 if c > 9999 else 0)} points"], 0


def do_receipt(a: list[str]) -> tuple[list[str], int]:
    w, i, had = 40, 0, {"--region": "", "--member": "", "--cash": ""}
    while i < len(a) and a[i].startswith("-"):
        name = low(a[i])
        if name == "--cash":
            had[name] = "yes"
        elif i + 1 == len(a) or name not in ("--width", "--region", "--member"):
            break
        else:
            i += 1
            if name == "--width":
                w = width(a[i])
            else:
                had[name] = a[i]
        i += 1
    if not 1 <= len(a) - i <= 20 or a[i].startswith("-"):
        return ["error: receipt needs 1 to 20 items like apple:1.20:3"], 2
    out, total, marks = [centre("SHOPCALC", w), "=" * w], 0, 0
    for item in a[i:]:
        name, *more = item.split(":")
        price = money(more[0]) if more else -1
        if price < 0:
            return [*out, f"error: bad item {item}"], 2
        n = max(uint(":".join(more[1:])), 0) if len(more) > 1 else 1
        cost, name = goods(price, n), name[:31]
        out.append(row(f"{n} x {name[:30]}", cost, w))
        total, marks = total + cost, marks + check(name)
    total = less(total, LEVELS.get(low(had["--member"]), 0))
    tax = part(total * TAXES.get(low(had["--region"]), 0), 10000)
    out += ["-" * w, row("tax", tax, w)]
    total += tax
    if had["--cash"]:
        total += -(total % 5) if total % 5 < 3 else 5 - total % 5
    return [*out, row("TOTAL", total, w), centre(f"no. {(total + len(a) * 37 + marks) % 90000 + 10000}", w)], 0


def main(args: list[str]) -> tuple[str, int]:
    """What shopcalc.exe prints for these arguments, and its exit code. Never an exception. One byte = one character, as in C."""
    a = [str(x).split("\0")[0].encode("utf-8", "replace").decode("latin-1") for x in args]
    if not a:
        return "shopcalc 1.4\nusage: shopcalc price|receipt|ship|split|change|points ...\n", 1
    if low(a[0]) not in PARTS:
        out, code = [f"error: unknown command {a[0]}"], 1
    else:
        out, code = {"price": do_price, "receipt": do_receipt, "ship": do_ship, "split": do_split, "change": do_change, "points": do_points}[low(a[0])](a[1:])
    return ("\n".join(out) + "\n").encode("latin-1").decode("utf-8", "replace"), code
