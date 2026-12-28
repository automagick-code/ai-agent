"""A QR code out of a text, as an SVG picture (ISO 18004: bytes, correction level M, versions 1 to 10 = up to 213 letters). Written here so that no library and no web page gets to see the code for pairing."""
from __future__ import annotations

from itertools import groupby

# version: (correction bytes for each block, [data bytes of each block])
BLOCKS = {1: (10, [16]), 2: (16, [28]), 3: (26, [44]), 4: (18, [32] * 2), 5: (24, [43] * 2), 6: (16, [27] * 4), 7: (18, [31] * 4), 8: (22, [38] * 2 + [39] * 2), 9: (22, [36] * 3 + [37] * 2), 10: (26, [43] * 4 + [44])}
MARKS = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}      # where the small squares stand
MASKS = (lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3, lambda r, c: (r // 2 + c // 3) % 2, lambda r, c: r * c % 2 + r * c % 3, lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2)
EXP, LOG = [1] * 512, [0] * 256
for _n in range(1, 512):
    EXP[_n] = EXP[_n - 1] << 1 ^ (0x11D if EXP[_n - 1] & 128 else 0)
for _n in range(255):
    LOG[EXP[_n]] = _n


def _correct(data: list[int], many: int) -> list[int]:
    """Reed-Solomon: the bytes that let the camera read it with a finger on it."""
    by = [1]
    for n in range(many):
        by = [a ^ b for a, b in zip([*by, 0], [0, *(EXP[LOG[x] + n] if x else 0 for x in by)])]
    rest = [*data, *[0] * many]
    for n in range(len(data)):
        if first := rest[n]:
            for k, x in enumerate(by):
                if x:
                    rest[n + k] ^= EXP[LOG[x] + LOG[first]]
    return rest[-many:]


def _bytes(data: bytes) -> tuple[int, list[int]]:
    """(version, all bytes in the order they are drawn)."""
    version = next((v for v, (_e, b) in BLOCKS.items() if len(data) + (3 if v > 9 else 2) <= sum(b)), 0)
    if not version:
        raise ValueError("That is too long for a QR code.")
    many, sizes = BLOCKS[version]
    bits = "0100" + f"{len(data):0{16 if version > 9 else 8}b}" + "".join(f"{b:08b}" for b in data) + "0000"
    bits = bits[:sum(sizes) * 8]
    bits += "0" * (-len(bits) % 8)
    full = [int(bits[n:n + 8], 2) for n in range(0, len(bits), 8)]
    full += [(0xEC, 0x11)[n % 2] for n in range(sum(sizes) - len(full))]
    blocks, at = [], 0
    for size in sizes:
        blocks.append(full[at:at + size])
        at += size
    checks = [_correct(b, many) for b in blocks]
    return version, [b[n] for n in range(max(sizes)) for b in blocks if n < len(b)] + [c[n] for n in range(many) for c in checks]


def _check(value: int, by: int, many: int) -> int:
    rest = value << many
    while rest.bit_length() > many:
        rest ^= by << rest.bit_length() - many - 1
    return value << many | rest


def _frame(version: int) -> list[list]:
    """What stands in every code of this size; None = free for data."""
    n = version * 4 + 17
    g = [[None] * n for _ in range(n)]
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):      # the three large squares and their white edge
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < n and 0 <= left + c < n:
                    g[top + r][left + c] = int(0 <= r <= 6 and 0 <= c <= 6 and max(abs(r - 3), abs(c - 3)) != 2)
    for y in MARKS[version]:
        for x in MARKS[version]:
            if g[y][x] is None:
                for r in range(-2, 3):
                    for c in range(-2, 3):
                        g[y + r][x + c] = int(max(abs(r), abs(c)) != 1)
    for k in range(8, n - 8):
        g[6][k] = g[k][6] = 1 - k % 2
    if version > 6:
        said = _check(version, 0x1F25, 12)
        for k in range(18):
            g[k // 3][n - 11 + k % 3] = g[n - 11 + k % 3][k // 3] = said >> k & 1
    _format(g, 0)
    return g


def _format(g: list[list], mask: int) -> None:
    n, said = len(g), _check(mask, 0x537, 10) ^ 0x5412      # level M is 00
    around = [*((8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)), (7, 8), *((r, 8) for r in (5, 4, 3, 2, 1, 0))]
    beside = [*((n - 1 - k, 8) for k in range(7)), *((8, n - 8 + k) for k in range(8))]
    for k in range(15):
        for r, c in (around[k], beside[k]):
            g[r][c] = said >> 14 - k & 1
    g[n - 8][8] = 1


def _bad(g: list[list]) -> int:
    """How hard it is to read: long runs, blocks, patterns like the large squares, too dark or too light."""
    n, out = len(g), 0
    for rows in (g, [list(c) for c in zip(*g)]):
        for row in rows:
            text = "".join(map(str, row))
            out += sum(many - 2 for _x, run in groupby(row) if (many := len(list(run))) >= 5)
            out += 40 * sum(text.startswith(p, k) for p in ("10111010000", "00001011101") for k in range(n - 10))
    out += 3 * sum(g[r][c] == g[r][c + 1] == g[r + 1][c] == g[r + 1][c + 1] for r in range(n - 1) for c in range(n - 1))
    return out + int(abs(sum(map(sum, g)) * 100 / n / n - 50) // 5) * 10


def matrix(text: str) -> list[list[int]]:
    """Rows of 0 (light) and 1 (dark)."""
    version, data = _bytes(text.encode("utf-8"))
    frame, n = _frame(version), version * 4 + 17
    bits = [b >> k & 1 for b in data for k in range(7, -1, -1)]
    way, up = [], True
    for right in [*range(n - 1, 7, -2), 5, 3, 1]:      # two columns at a time, up and down; column 6 is left out
        for r in range(n - 1, -1, -1) if up else range(n):
            way += [(r, c) for c in (right, right - 1) if frame[r][c] is None]
        up = not up
    best = None
    for m, mask in enumerate(MASKS):
        g = [row[:] for row in frame]
        for k, (r, c) in enumerate(way):
            g[r][c] = (bits[k] if k < len(bits) else 0) ^ (not mask(r, c))
        _format(g, m)
        if best is None or _bad(g) < best[0]:
            best = _bad(g), g
    return best[1]


def svg(text: str) -> str:
    """Black on white with the white edge it needs."""
    g = matrix(text)
    n = len(g) + 8
    dark = "".join(f"M{c + 4} {r + 4}h1v1h-1z" for r, row in enumerate(g) for c, x in enumerate(row) if x)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h{n}v{n}H0z"/><path d="{dark}"/></svg>'
