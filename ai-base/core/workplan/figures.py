"""Numbers in a text the model writes, checked against what the tools really returned (12-17: "696 MB" became "69.6 MB", taken from the
column next to it). Plain code: every number that matters must stand in a tool answer, the user's message or an earlier step's result.
A number that is close to one there (rounded, or in other units) counts as found; the check only points out, it never rewrites."""
from __future__ import annotations

import re

_UNIT = (r"(?:%|percent|×|x(?![a-z])|times\b|[KMGT]i?B\b|bytes?\b|KB\b|kb\b|mb\b|gb\b|ms\b|milliseconds?\b|µs\b|us\b|s\b|sec(?:onds?)?\b|min(?:utes?)?\b|"
         r"tokens?(?:/s| per second)?\b|tok/s\b|t/s\b|docs?/s\b|per second\b|dims?\b|dimensions?\b|lines?\b|files?\b|tests?\b|rows?\b|calls?\b)")
_NUM = re.compile(r"(?<![\w.@#/\\:-])~?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![\w.]*[\\/])(?:(?=\s*" + _UNIT + r")|(?![A-Za-z_]))(?:\s*(" + _UNIT + r"))?", re.I)
_SKIP_LINE = re.compile(r"^\s*(?:```|import |from |def |class |[$>] )")
_SIZE = {"b": 1, "byte": 1, "bytes": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "kib": 1024, "mib": 1024 ** 2, "gib": 1024 ** 3, "tib": 1024 ** 4}
_TIME = {"ms": 1, "millisecond": 1, "milliseconds": 1, "µs": 1e-3, "us": 1e-3, "s": 1000, "sec": 1000, "second": 1000, "seconds": 1000,
         "min": 60000, "minute": 60000, "minutes": 60000}
CLOSE = 0.012           # 1.2 %: "138 ms" for 137.9 ms, "1.6 GB" for 1603 MB is checked in its own units below
CONVERTED = 0.04


def _kind(unit: str) -> tuple[str, float]:
    """("size", factor to bytes) / ("time", factor to ms) / (other kind, 1) / ("", 1) without a unit."""
    u = (unit or "").lower().strip()
    if not u:
        return "", 1.0
    if u in _SIZE:
        return "size", _SIZE[u]
    if u in _TIME:
        return "time", _TIME[u]
    if u in ("%", "percent"):
        return "pct", 1.0
    if u in ("×", "x", "times"):
        return "ratio", 1.0
    if "/s" in u or "per second" in u:
        return "speed", 1.0
    return u.rstrip("s"), 1.0


def found(text: str) -> list[dict]:
    """The numbers in text with their unit kind. Small whole numbers without a unit (step 3, 5 files), years and version parts are left out."""
    out = []
    for line in str(text or "").splitlines():
        if _SKIP_LINE.match(line):
            continue
        for m in _NUM.finditer(line):
            raw, unit = m[1], m[2] or ""
            value = float(raw.replace(",", ""))
            kind, factor = _kind(unit)
            whole = "." not in raw
            if whole and len(raw.replace(",", "")) >= 8:
                continue                                  # an id, a phone or ISBN number, not an amount
            if not kind and whole and (value < 100 or 1900 <= value <= 2100):
                continue
            if kind in ("line", "file", "test", "row", "call", "dim", "dimension") and value < 100 or unit.strip() == "×" and whole and value <= 20:
                continue
            out.append({"text": (m[0].lstrip("~")).strip(), "value": value, "kind": kind, "base": value * factor, "line": line.strip()[:200]})
    return out


def _same(a: dict, b: dict) -> bool:
    if a["kind"] and b["kind"] and a["kind"] != b["kind"]:
        return False
    if a["value"] == b["value"]:
        return True
    if a["kind"] in ("size", "time") and a["kind"] == b["kind"]:
        x, y = a["base"], b["base"]
        alt = y * (1.024 ** 3 if a["kind"] == "size" else 1)
        return any(abs(x - z) <= CONVERTED * max(abs(z), 1e-9) for z in (y, alt)) and (a["value"] != b["value"] * 10 and b["value"] != a["value"] * 10)
    return abs(a["value"] - b["value"]) <= CLOSE * max(abs(b["value"]), 1e-9)


def unbacked(draft: str, sources: list[str], most: int = 6) -> list[tuple[dict, list[dict]]]:
    """[(number in the draft that no source has, [nearest ones in the sources])]."""
    have = [n for s in sources for n in found(s)]
    out, seen = [], set()
    for n in found(draft):
        key = (n["value"], n["kind"])
        if key in seen or any(_same(n, h) for h in have):
            continue
        seen.add(key)
        near = sorted((h for h in have if not n["kind"] or not h["kind"] or h["kind"] == n["kind"]),
                      key=lambda h: abs(h["value"] - n["value"]) / max(abs(n["value"]), 1e-9))
        mixed = [h for h in have if h["kind"] and n["kind"] and h["kind"] != n["kind"] and abs(h["value"] - n["value"]) <= CLOSE * max(abs(h["value"]), 1e-9)]
        tens = [h for h in have if (not h["kind"] or h["kind"] == n["kind"]) and h["value"] and abs(h["value"] / n["value"] - 10) < 0.02 or (h["value"] and abs(n["value"] / h["value"] - 10) < 0.02)]
        near = [h for h in near[:2] if abs(h["value"] - n["value"]) <= 0.5 * max(abs(n["value"]), 1e-9)]
        hint = list(dict.fromkeys(id(h) for h in mixed + tens + near))
        rows = {id(h): h for h in have}
        out.append((n, [rows[i] for i in hint][:3]))
        if len(out) >= most:
            break
    return out


def say(rows: list[tuple[dict, list[dict]]], what: str) -> str:
    lines = [f"Not saved yet: {len(rows)} number(s) in {what} stand in no tool answer of this job. Copy numbers exactly from the results; "
             "if you worked one out yourself, say how (\"about 10x: 696 / 70\")."]
    for n, near in rows:
        lines.append(f"- {n['text']}  (in: \"{n['line'][:120]}\")")
        for h in near:
            lines.append(f"    nearby in the results: {h['text']}  (\"{h['line'][:120]}\")")
    lines.append("Fix them and send it again. If they are right as they are, send it again unchanged.")
    return "\n".join(lines)
