"""What the long test jobs (tasks/long_jobs.py) are built with: ordinary helper code around the few places that matter, and the hands of the hidden checks."""
from __future__ import annotations

import random
import re
from pathlib import Path

from tasks import lang_gate
from tasks.lang_code import out_of, value
from tasks.lang_gate import read

__all__ = ["fill", "rows", "text_of", "val", "put", "read", "ran_tests", "tests_ok", "put_on", "world_size", "numbers"]

# ONE/MANY: the thing and its plural; KT a text value, KN a number, KD a day (2026-05-20)
POOL = ['''
def find_ONE(rows, id):
    """The ONE with this id, or None."""
    for row in rows:
        if str(row["id"]) == str(id):
            return row
    return None
''', '''
def next_ONE_id(rows):
    """The next free number. Holes are not filled, so an old number never comes back."""
    highest = 0
    for row in rows:
        highest = max(highest, int(row["id"]))
    return highest + 1
''', '''
def change_ONE(rows, id, **values):
    """Puts new values into the ONE. True when it is there."""
    for row in rows:
        if str(row["id"]) == str(id):
            row.update(values)
            return True
    return False
''', '''
def remove_ONE(rows, id):
    """Takes the ONE off the list and gives it back, None when there was none."""
    for place, row in enumerate(rows):
        if str(row["id"]) == str(id):
            return rows.pop(place)
    return None
''', '''
def MANY_by_KT(rows):
    """{KT: [MANY]}, in the order they came."""
    out = {}
    for row in rows:
        out.setdefault(row.get("KT", ""), []).append(row)
    return out
''', '''
def search_MANY(rows, word):
    """MANY with this word in any value, capital letters or not."""
    word = word.strip().lower()
    if not word:
        return list(rows)
    found = []
    for row in rows:
        if any(word in str(value).lower() for value in row.values()):
            found.append(row)
    return found
''', '''
def KN_sum(rows):
    """All KN of these MANY together; a ONE without one counts as nothing."""
    total = 0
    for row in rows:
        total += row.get("KN") or 0
    return round(total, 2)
''', '''
def KN_middle(rows):
    """The one in the middle, so that a single very big KN does not count for much."""
    values = sorted(row["KN"] for row in rows if row.get("KN") is not None)
    if not values:
        return 0
    half = len(values) // 2
    if len(values) % 2:
        return values[half]
    return round((values[half - 1] + values[half]) / 2, 2)
''', '''
def KN_steps(rows, steps=(10, 100, 1000)):
    """How many MANY have a KN up to each step, and how many are above all of them."""
    out = {step: 0 for step in steps}
    above = 0
    for row in rows:
        for step in steps:
            if (row.get("KN") or 0) <= step:
                out[step] += 1
                break
        else:
            above += 1
    out["more"] = above
    return out
''', '''
def MANY_between(rows, first, last):
    """MANY with a KD from first to last, both days belong to it."""
    out = []
    for row in rows:
        day = str(row.get("KD") or "")[:10]
        if day and first <= day <= last:
            out.append(row)
    return out
''', '''
def oldest_ONE(rows):
    """The one with the earliest KD. Those without a KD are not looked at."""
    have = [row for row in rows if row.get("KD")]
    if not have:
        return None
    return min(have, key=lambda row: row["KD"])
''', '''
def MANY_per_month(rows):
    """{"2026-05": 3} how many MANY each month has."""
    out = {}
    for row in rows:
        month = str(row.get("KD") or "")[:7]
        if month:
            out[month] = out.get(month, 0) + 1
    return dict(sorted(out.items()))
''', '''
def ONE_errors(row):
    """What is wrong with this ONE, as sentences. An empty list means it can be kept."""
    out = []
    if not str(row.get("KT") or "").strip():
        out.append("the KT is missing")
    if row.get("KN") is not None and not isinstance(row["KN"], (int, float)):
        out.append("the KN is not a number")
    day = row.get("KD")
    if day and (len(str(day)) < 10 or str(day)[4] != "-"):
        out.append("the KD is not a day")
    return out
''', '''
def same_ONE(one, other, but=("id",)):
    """Are the two the same, apart from these values?"""
    names = (set(one) | set(other)) - set(but)
    for name in names:
        if one.get(name) != other.get(name):
            return False
    return True
''', '''
def double_MANY(rows):
    """Pairs of numbers that are the same ONE twice."""
    out = []
    for place, row in enumerate(rows):
        for other in rows[place + 1:]:
            if {k: v for k, v in row.items() if k != "id"} == {k: v for k, v in other.items() if k != "id"}:
                out.append((row["id"], other["id"]))
    return out
''', '''
def merge_MANY(rows, others):
    """Others come in; a ONE with the same id is replaced, new ones go to the end."""
    places = {str(row["id"]): n for n, row in enumerate(rows)}
    out = list(rows)
    for other in others:
        place = places.get(str(other["id"]))
        if place is None:
            out.append(other)
        else:
            out[place] = other
    return out
''', '''
def ONE_changes(old, new):
    """What is different between two states of a ONE: {name: (before, after)}."""
    out = {}
    for name in sorted(set(old) | set(new)):
        if old.get(name) != new.get(name):
            out[name] = (old.get(name), new.get(name))
    return out
''', '''
def MANY_page(rows, number=1, size=20):
    """One page of a long list. Pages count from 1; a page that is not there is empty."""
    if size < 1:
        raise ValueError("a page needs at least one ONE")
    start = (max(1, number) - 1) * size
    return rows[start:start + size]
''', '''
def MANY_width(rows, name="KT", most=30):
    """How wide the column must be so that every KT fits, but never wider than most."""
    widest = len(name)
    for row in rows:
        widest = max(widest, len(str(row.get(name, ""))))
    return min(widest, most)
''', '''
def ONE_columns(row, names, widths):
    """The ONE as one line with columns; what is too long is cut and gets a dot."""
    parts = []
    for name, width in zip(names, widths):
        value = str(row.get(name, ""))
        if len(value) > width:
            value = value[:width - 1] + "."
        parts.append(value.ljust(width))
    return " ".join(parts).rstrip()
''', '''
def biggest_MANY(rows, most=3):
    """The MANY with the highest KN first. With the same KN the older one wins."""
    return sorted(rows, key=lambda row: (-(row.get("KN") or 0), str(row.get("KD") or "")))[:most]
''', '''
def KT_list(rows):
    """Every KT once, sorted, for a list to choose from."""
    out = set()
    for row in rows:
        value = str(row.get("KT") or "").strip()
        if value:
            out.add(value)
    return sorted(out, key=str.lower)
''', '''
def clean_ONE(row):
    """A copy without blanks around the texts and without empty values."""
    out = {}
    for name, value in row.items():
        if isinstance(value, str):
            value = " ".join(value.split())
        if value not in (None, ""):
            out[name] = value
    return out
''', '''
def MANY_from_lines(text, names, sign=";"):
    """Reads MANY that somebody pasted: one line each, the values in the order of names."""
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = [part.strip() for part in line.split(sign)]
        if len(parts) != len(names):
            raise ValueError(f"line {number} has {len(parts)} values, not {len(names)}")
        out.append(dict(zip(names, parts)))
    return out
''', '''
def MANY_to_lines(rows, names, sign=";"):
    """The other way round: text for pasting."""
    lines = []
    for row in rows:
        lines.append(sign.join(str(row.get(name, "")).replace(sign, " ") for name in names))
    return "\\n".join(lines)
''', '''
def move_ONE(rows, id, place):
    """Puts the ONE at another place of the list, 1 is the top. True when it moved."""
    for now, row in enumerate(rows):
        if str(row["id"]) == str(id):
            target = min(max(1, place), len(rows)) - 1
            if target == now:
                return False
            rows.insert(target, rows.pop(now))
            return True
    return False
''', '''
def KN_share(rows, id):
    """Which part of the whole KN this ONE has, between 0 and 1."""
    whole = sum(row.get("KN") or 0 for row in rows)
    if not whole:
        return 0
    for row in rows:
        if str(row["id"]) == str(id):
            return round((row.get("KN") or 0) / whole, 4)
    return 0
''', '''
def first_free_KT(rows, wish):
    """"box" is taken -> "box 2", "box 3" and so on."""
    taken = {str(row.get("KT", "")).lower() for row in rows}
    if wish.lower() not in taken:
        return wish
    number = 2
    while f"{wish} {number}".lower() in taken:
        number += 1
    return f"{wish} {number}"
''', '''
def missing_KD(rows):
    """Numbers of the MANY nobody wrote a KD for."""
    out = []
    for row in rows:
        if not row.get("KD"):
            out.append(row["id"])
    return out
''', '''
def split_MANY(rows, parts):
    """Deals the MANY out to so many lists, one after the other, as with cards."""
    if parts < 1:
        raise ValueError("at least one part")
    out = [[] for _ in range(parts)]
    for number, row in enumerate(rows):
        out[number % parts].append(row)
    return out
''', '''
def longest_gap(rows):
    """The most days between two MANY that follow each other, by KD."""
    from datetime import date
    days = sorted(date.fromisoformat(str(row["KD"])[:10]) for row in rows if row.get("KD"))
    longest = 0
    for before, after in zip(days, days[1:]):
        longest = max(longest, (after - before).days)
    return longest
''', '''
def ONE_text(row):
    """The ONE for a person: every value on a line of its own, names first."""
    width = max((len(str(name)) for name in row), default=0)
    lines = []
    for name, value in row.items():
        if isinstance(value, list):
            value = ", ".join(str(part) for part in value) or "-"
        lines.append(f"{str(name).ljust(width)}  {value if value not in (None, '') else '-'}")
    return "\\n".join(lines)
''']


def fill(one: str, many: str, kt: str = "name", kn: str = "amount", kd: str = "day", n: int = 18, seed: int = 0) -> str:
    """n ordinary helper functions about this thing. Another seed, another choice, always the same for the same seed."""
    some = random.Random(f"{one}{seed}").sample(POOL, min(n, len(POOL)))
    put_in = {"ONE": one, "MANY": many, "KT": kt, "KN": kn, "KD": kd}
    text = "\n".join(re.sub(r"(?<![A-Z])(?:ONE|MANY|KT|KN|KD)(?![A-Z])", lambda m: put_in[m[0]], t) for t in some)
    # the same thing may be named twice in one file (big single files): longest_gap becomes longest_order_gap
    return "\n" + text.replace("longest_gap", f"longest_{one}_gap").replace(f"{kn}_sum", f"{one}_{kn}_sum").replace(f"{kn}_middle", f"{one}_{kn}_middle").replace(f"{kn}_steps", f"{one}_{kn}_steps").replace(f"{kn}_share", f"{one}_{kn}_share").replace(f"{kt}_list", f"{one}_{kt}_list").replace(f"missing_{kd}", f"missing_{one}_{kd}").replace(f"first_free_{kt}", f"first_free_{one}_{kt}")


# ---------- the hands of the checks ----------
def text_of(w, *args) -> str:
    return "\n".join(x.rstrip() for x in out_of(w.root, *args).strip().split("\n"))


def rows(w, *args) -> list[str]:
    """What the program prints, main.py started with these words; empty lines do not count."""
    return [x for x in text_of(w, "main.py", *args).split("\n") if x.strip()]


def val(w, code: str) -> str:
    return value(w.root, code)


def put(w, name: str, text: str) -> None:
    """The checks work on a copy, so they may lay out their own data."""
    p = Path(w.root) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def ran_tests(w, folder: str = "tests") -> tuple[bool, int]:
    code, said = lang_gate.runs(w.root, "-c", f"import sys, unittest; sys.dont_write_bytecode = True; sys.path.insert(0, '.'); unittest.main(module=None, argv=['x', 'discover', '-s', '{folder}'])")
    m = re.search(r"Ran (\d+) test", said)
    return code == 0, int(m[1]) if m else 0


def tests_ok(w, least: int, folder: str = "tests") -> bool:
    """The program's own tests pass, and nobody threw some away to get there."""
    good, n = ran_tests(w, folder)
    return good and n >= least


def numbers(text: str) -> list[float]:
    """Every number of a text, 1,234.50 and 1.234,50 alike."""
    out = []
    for x in re.findall(r"\d[\d.,']*\d|\d", text):
        x = x.replace("'", "")
        last = max(x.rfind("."), x.rfind(","))
        if last >= 0 and len(x) - last - 1 != 3 or last >= 0 and x.count(x[last]) == 1 and x[last] != "," and len(x) - last - 1 != 3:
            x = re.sub(r"[.,]", "", x[:last]) + "." + x[last + 1:]
        else:
            x = re.sub(r"[.,]", "", x)
        out.append(float(x))
    return out


def put_on(root: Path, good: dict) -> None:
    """Edits onto a world: {file: [(old, new), ...] or the whole text or None = away}. Each old text stands there exactly once."""
    for name, change in good.items():
        p = Path(root) / name
        if change is None:
            p.unlink()
            continue
        if not isinstance(change, str):
            text = p.read_text(encoding="utf-8")
            for old, new in change:
                if text.count(old) != 1:
                    raise AssertionError(f"{name}: {text.count(old)} times: {old!r}")
                text = text.replace(old, new)
            change = text
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(change, encoding="utf-8")


def world_size(files: dict) -> int:
    """Tokens to read all of it, reckoned low (4 letters a token; the app itself reckons 3)."""
    return sum(len(t) for t in files.values()) // 4
