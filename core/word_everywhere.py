"""One word goes out of a whole project: "we do not say client any more but member" (test "school", 12-27 20:27: 32 of 40 minutes, 80,000 tokens of thinking for this one step, name by name).
change_where with everywhere: also inside longer names (find_client, Clients), in texts, comments and data, with the same capitals. What must stay is said in but: files, folders, or longer words such as client_id."""
from __future__ import annotations

import re
from pathlib import Path

WORDY = re.compile(r"[\w$]+")
SHOWN = 14


def split(text: str) -> list[str]:
    return [x.strip().strip("\"'`").replace("\\", "/").removeprefix("./").rstrip("/") for x in re.split(r"[,;|\n]+|\s+and\s+", text or "") if x.strip().strip("\"'`")]


def in_files(name: str, listed: list[str]) -> bool:
    """name: "school/bank.py". listed: "bank.py", "school/bank.py", "docs" (a folder), "*.md"."""
    low, last = name.lower(), name.lower().rsplit("/", 1)[-1]
    return any(low == x or low.endswith("/" + x) or f"/{low}".find(f"/{x}/") >= 0 or x.startswith("*.") and last.endswith(x[1:]) for x in map(str.lower, listed))


def like(found: str, new: str) -> str:
    """The capitals of what stood there."""
    if len(found) > 1 and found.isupper():
        return new.upper()
    return new[:1].upper() + new[1:] if found[:1].isupper() else new


def places(text: str, what: str, new: str, stay: list[str]) -> list[tuple[int, int, str]]:
    """[(from, to, what stands there then)], none inside of a word that must stay."""
    keep = [m.span() for w in stay for m in re.finditer(rf"(?<![\w$]){re.escape(w)}(?![\w$])", text, re.I)]
    return [(m.start(), m.end(), like(m[0], new)) for m in re.finditer(re.escape(what), text, re.I) if not any(a <= m.start() and m.end() <= b for a, b in keep)]


def forms(text: str, spots: list[tuple[int, int, str]]) -> dict[tuple[str, str], int]:
    """{(client_text, member_text): 3}: the whole words as they were and are."""
    out: dict[tuple[str, str], int] = {}
    for m in WORDY.finditer(text):
        mine = [(a, b, put) for a, b, put in spots if m.start() <= a and b <= m.end()]
        if mine:
            now, last = "", m.start()
            for a, b, put in mine:
                now, last = now + text[last:a] + put, b
            pair = (m[0], now + text[last:m.end()])
            out[pair] = out.get(pair, 0) + len(mine)
    return out


def clash(text: str, pairs) -> list[str]:
    """New names that stood in this file already: two things would be called the same."""
    words = set(WORDY.findall(text))
    return sorted({new for old, new in pairs if new in words})


def say(look, changed: dict, failed: list[str], stays: dict[str, int], names: list[str]) -> str:
    """The answer: counted, not every line. changed: {file: forms}. names: files that carry the word in their own name."""
    total: dict[tuple[str, str], int] = {}
    for got in changed.values():
        for k, n in got.items():
            total[k] = total.get(k, 0) + n
    many = sum(total.values())
    if not many and not failed:
        return f"\"{look.what}\" stands nowhere in {len(look.texts)} files" + (", but for what you left out." if stays else ".")
    out = [f"{many} places changed in {len(changed)} files: " + ", ".join(f"{n} ({sum(v.values())})" for n, v in list(changed.items())[:40]) + "."] if many else ["Nothing was changed."]
    rows = sorted(total.items(), key=lambda x: -x[1])
    if rows:
        out.append("Words: " + ", ".join(f"{a} -> {b} ({n})" for (a, b), n in rows[:SHOWN]) + (f" and {len(rows) - SHOWN} more of the same kind" if len(rows) > SHOWN else "") + ".")
    if stays:
        out.append("Left as you said: " + ", ".join(f"{n} ({k})" for n, k in stays.items()) + ".")
    if failed:
        out.append("NOT CHANGED: " + "; ".join(failed))
    if names:
        out.append("The file's own name has the word too, and the program now looks for the new one: rename " + ", ".join(names) + ".")
    return "\n".join([*out, *look.notes])


def files_named(paths: list[Path], look, listed: list[str]) -> list[str]:
    return [f"{look.name(p)} to {re.sub(re.escape(look.what), lambda m: like(m[0], look.new.strip()), p.name, flags=re.I)}" for p in paths if look.what.lower() in p.name.lower() and not in_files(look.name(p), listed)][:20]
