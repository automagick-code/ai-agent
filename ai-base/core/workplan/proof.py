"""The proof of an answer is copied by the app out of the tool's own answer. The model only says where it stands."""
from __future__ import annotations

import re

from .. import alike

_LABEL = re.compile(r"^\[[\w ]+, call \d+: [^\]\n]*\]\n")
MOST_LINES, MOST_CHARS, WIDE = 14, 1400, 240


def body(raw: str) -> str:
    """The answer without the label line the app put in front."""
    return _LABEL.sub("", str(raw), count=1)


def table(raw: str) -> dict[int, str]:
    """line number -> line. The file's own numbers when the answer shows them ("38| ..."), else counted."""
    rows = body(raw).split("\n")
    own = {int(m[1]): row for row in rows if (m := re.match(r"\s*(\d+)\| ?", row))}
    if len(own) >= 1 and len(own) >= len(rows) // 2 - 2:
        return own
    found = {}
    for row in rows:                                  # search_files: "core/recall.py:38: text"
        m = re.match(r"[^\s:][^:\n]*:(\d+)[:\-] ", row)
        if m:
            found.setdefault(int(m[1]), row)
    return found if found else dict(enumerate(rows, 1))


def _cut(line: str) -> str:
    line = line.rstrip()
    return line if len(line) <= WIDE else line[:WIDE] + " ..."


def _score(line: str, wanted: tuple) -> float:
    have = alike.parts(line)
    return len(have[0] & wanted[0]) + 3 * len((have[1] - {"not"}) & wanted[1])


def best(raw: str, text: str, most: int = 4) -> list[int]:
    """The line numbers that have most in common with text."""
    wanted, rows = alike.parts(text), table(raw)
    ranked = sorted(((_score(line, wanted), -n) for n, line in rows.items() if line.strip()), reverse=True)
    return sorted(-n for score, n in ranked[:most] if score > 0)


def refs(text, known: set[int]) -> list[tuple[int | None, list[int], list[str]]]:
    """[(call number or None, lines, quotes)] from "call 12: 38, 60-62; call 13" or a list of such pieces."""
    pieces = text if isinstance(text, list) else re.split(r"[;\n]+|(?<=\d)\s+and\s+(?=call)|,\s*(?=call\s*#?\d)", str(text or ""))
    out = []
    for piece in pieces:
        piece = str(piece if not isinstance(piece, dict) else " ".join(f"{k} {v}" for k, v in piece.items())).strip()
        if not piece:
            continue
        quotes = [a or b for a, b in re.findall(r"\"([^\"]{6,})\"|“([^”]{6,})”", piece)]
        rest = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", piece)
        number, m = None, re.search(r"\bcalls?\W*(\d+)", rest, re.I)
        if m:
            number, rest = int(m[1]), rest[:m.start()] + " " + rest[m.end():]
        elif (m := re.match(r"\W*(\d+)\s*(?:[:(]|$)", rest)) and int(m[1]) in known:
            number, rest = int(m[1]), rest[m.end():]
        lines = []
        for a, b in re.findall(r"(?<![\w.])L?(\d+)(?:\s*(?:-|–|to|\.\.)\s*L?(\d+))?(?![\w.])", rest):
            lines += range(int(a), min(int(b or a), int(a) + 60) + 1)
        out.append((number if number in known else None, lines, quotes))
    return out


def copy(answer: str, where, calls: list[dict], raws: dict[int, str]) -> tuple[str, bool]:
    """(the copied lines with their source, did the model itself point at them?). calls: the calls of this step."""
    known = {c["number"] for c in calls}
    by = {c["number"]: c for c in calls}
    chosen: dict[int, set[int]] = {}
    pointed = False
    for number, lines, quotes in refs(where, known):
        spots = [number] if number else [c["number"] for c in reversed(calls) if c["ok"]]
        for n in spots:
            rows = table(raws.get(n, ""))
            hit = {x for x in lines if x in rows} | {x for x, line in rows.items() for q in quotes if " ".join(q.split()).lower() in " ".join(line.split()).lower()}
            if hit:
                chosen.setdefault(n, set()).update(hit)
                pointed = True
                break
        if number and number not in chosen:
            chosen[number] = set(best(raws.get(number, ""), answer))
            pointed = pointed or bool(chosen[number])
    if not chosen:
        good = [c for c in calls if c["ok"]] or calls
        ranked = sorted(good, key=lambda c: (sum(_score(table(raws.get(c["number"], "")).get(x, ""), alike.parts(answer)) for x in best(raws.get(c["number"], ""), answer)), c["number"]),
                        reverse=True)
        for c in sorted(ranked[:3], key=lambda c: c["number"]):
            chosen[c["number"]] = set(best(raws.get(c["number"], ""), answer, 3))
    out, used = [], 0
    for n in sorted(chosen):
        rows, head = table(raws.get(n, "")), f"call {n} {by[n]['tool']} {by[n]['what']}".rstrip() + ("" if by[n]["ok"] else " (FAILED)")
        out.append(head)
        for x in sorted(chosen[n])[:MOST_LINES]:
            line = _cut(rows[x])
            line = "  " + (line if re.match(r"\s*\d+\|(?: |$)|[^\s:][^:]*:\d+[:\-] ", line) else f"{x}| {line}")
            if used + len(line) > MOST_CHARS:
                out.append("  ...")
                return "\n".join(out), pointed
            used += len(line)
            out.append(line)
    return "\n".join(out), pointed


def gist(name: str, goal: str, raw: str, ok: bool) -> str:
    """One call in a line or two: what came out of it, as far as plain code can tell."""
    text = body(raw).strip()
    if not text:
        return ""
    lines = [x for x in text.split("\n") if x.strip()]
    if not ok:
        return _cut(next((x for x in lines if re.search(r"error|fail|not |denied|missing", x, re.I)), lines[0]))
    if name in ("write_file", "edit_file", "delete", "undo"):
        return _cut(lines[0])
    if name in ("run_command", "tool", "program"):
        return _cut(lines[-1] if len(lines[-1]) > 3 else lines[0])
    if len(lines) <= 3:
        return " / ".join(_cut(x) for x in lines)
    rows = table(raw)
    picked = [rows[n] for n in best(raw, goal, 2)]
    tail = [lines[-1]] if lines[-1].startswith("[") else []
    return " / ".join(_cut(x.strip())[:160] for x in (picked or lines[:1]) + tail)
