"""What the model gets to read of an answer: for tests the count and only the failing ones, for long texts the head, the tail and the lines with errors."""
from __future__ import annotations

import re

from . import desk_projects
from .desk_sort import BLOCK, clean

MOST, EACH = 3500, 900
BAD = re.compile(r"error|exception|traceback|fail|fatal|cannot|can't|not found|denied|warning", re.I)


def cut(text: str, most: int) -> str:
    return text if len(text) <= most else f"{text[:most // 3].rstrip()}\n[...]\n{text[-most * 2 // 3:].lstrip()}"


def tests(text: str) -> str:
    """"" = this is no answer of a test program the app can read."""
    m = re.findall(r"^Ran (\d+) tests? in [^\n]*", text, re.M)
    if m:
        end = (re.findall(r"^(?:OK|FAILED|NO TESTS RAN)[^\n]*", text, re.M) or [""])[-1]
        return _listed(f"Ran {m[-1]} test{'' if m[-1] == '1' else 's'}: {end or 'no result'}", [(f"{kind}: {name}", body) for kind, name, body in BLOCK.findall(text)])
    m = re.findall(r"^(?:=+ )?((?:\d+ (?:failed|passed|errors?|skipped|warnings?|deselected|xfailed|xpassed)[, ]*)+ in [\d.]+ ?s)", text, re.M)
    if m:
        parts = re.split(r"^_{3,} (.+?) _{3,}$", re.split(r"^=+ (?:short test summary|warnings summary)", text, flags=re.M)[0], flags=re.M)
        return _listed(m[-1], list(zip(parts[1::2], parts[2::2])))
    m = re.search(r"^(?:#|\u2139) tests \d+[^\n]*", text, re.M)
    if m:
        count = " ".join(re.findall(r"^(?:#|\u2139) ((?:tests|pass|fail) \d+)", text, re.M))
        return _listed(count, [(x[0], x[1]) for x in re.findall(r"^\s*(not ok \d+[^\n]*|\u2716 [^\n]*)\n((?:(?!^\s*(?:not )?ok \d|^\s*[\u2714\u2716#\u2139] ).*\n)*)", text, re.M)])
    return ""


def _listed(count: str, failing: list) -> str:
    out, same = [count], {}
    for name, body in failing:
        same.setdefault(re.sub(r"\d+", "", body.strip().split("\n")[-1]) if len(failing) > 8 else name, []).append((name, body))
    for rows in list(same.values())[:8]:
        out.append(f"{rows[0][0]}\n{cut(re.sub(r'^-{20,}$', '', rows[0][1], flags=re.M).strip(), EACH)}" + (f"\n(the same with {len(rows) - 1} more: {', '.join(n for n, _b in rows[1:7])})" if len(rows) > 1 else ""))
    if len(same) > 8:
        out.append(f"and {len(same) - 8} more: " + ", ".join(r[0][0] for r in list(same.values())[8:30]))
    return "\n\n".join(out)


def long(text: str, most: int = MOST) -> str:
    if len(text) <= most:
        return text
    rows = text.split("\n")
    if len(rows) <= 45:
        return cut(text, most)
    short = lambda x: x if len(x) <= 300 else x[:300] + " [...]"   # noqa: E731
    middle = [f"{n}: {short(x)}" for n, x in enumerate(rows[12:-28], 13) if BAD.search(x)]
    return cut("\n".join([*map(short, rows[:12]), f"[... {len(rows) - 40} of {len(rows)} lines left out" + (f"; {len(middle)} of them with an error or a warning{', the first 12' if len(middle) > 12 else ''}:" if middle else "") + "]", *middle[:12], *(["[...]"] if middle else []), *map(short, rows[-28:])]), most * 2)


def part(output: str, testing: bool, root=None) -> str:
    files = "\n".join(re.findall(r"^\[(?:Files in )[^\n]*\]", str(output), re.M))
    text = clean(output).strip()
    text = "" if text == "(done, no output)" else text
    said = testing and tests(text) or root and desk_projects.mistakes(text, root) or long(text) or "(it said nothing)"
    return said + (f"\n{files}" if files else "")
