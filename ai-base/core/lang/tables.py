"""THE APP COUNTS. One count over the tables of sheets.py: the model only says what is to be counted (which column, which rows), never writes a program and never adds up itself.
A wrong number that looks right is the worst that can happen here: whatever was unclear, left out or taken twice is said in the result ("careful: ...")."""
from __future__ import annotations

import ast
import difflib
import math
import re
from collections import Counter
from datetime import datetime

from .sheets import FOLDER, Table, joined, of_file, of_folder, same_rows      # noqa: F401  (used from here by finders.py and find_out)
from .values import Reader, day, norm, number, parts, span      # noqa: F401

WHAT = {"count": "how many rows", "sum": "add up a column", "average": "the average of a column", "biggest": "the rows with the biggest value (or the latest date)", "smallest": "the rows with the smallest value (or the earliest date)",
        "different values": "how often each value of a column occurs, the most frequent first (which word, shop or name comes most often)", "show": "the rows themselves"}
TESTS = ("is", "is not", "contains", "does not contain", "more than", "less than", "at least", "at most", "is empty", "is not empty")
PARTS = ("", "year", "month", "day", "weekday")
EPOCH = datetime(1970, 1, 1)                          # not timestamp(): Windows can not do that before 1970
WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _plain(x: float) -> str:
    if abs(x - round(x)) < 1e-9 * max(1.0, abs(x)) and (x == 0 or round(x) != 0):
        return str(int(round(x)))
    return f"{x:.2f}" if abs(x) >= 1 or abs(x * 100 - round(x * 100)) < 1e-9 else f"{x:.4g}"


def _cell(value, most: int = 80) -> str:
    return " ".join(str(value).split())[:most]


def _row(r) -> str:
    return " | ".join(_cell(v) for v in r)


# ---------- which tables ----------
def belong(tables: list[Table], used: list[str]) -> tuple[list[Table], list[str]]:
    """Which of the named tables really go into one count, and what is said about the others. 12-24: a sum over three bank lists also took "the files of the folder"."""
    used, low = {str(c).lower() for c in used}, lambda t: {c.lower() for c in t.columns}      # noqa: E731
    keep = [t for t in tables if used <= low(t) | {"from"}] or tables
    if len(keep) > 1:                                 # the list and the same list with what belongs to it: every row would count twice
        keep = [t for t in keep if not t.link or not any(x is not t and (x.name == t.link[1].name or x.link and x.link[1].name == t.link[1].name and keep.index(x) < keep.index(t)) for x in keep)]
        keep = [t for t in keep if t.name != FOLDER] or keep
        files = {t.name.split("#")[0] for t in keep if not t.name.endswith(("#lines", "#words"))}      # the rows of a file and its lines are the same thing
        keep = [t for t in keep if not (t.name.endswith(("#lines", "#words")) and t.name.split("#")[0] in files)]
    gone = [t.name for t in tables if not any(t is k for k in keep)]
    keep, twice = same_rows(keep) if len(keep) > 1 else (keep, [])
    return keep, ([f"not counted, because it does not belong to this: {', '.join(gone[:8])}"] if gone else []) + twice


class View:
    """Several tables as one: the same column is the same column, however it is written there; and each table is read in its own way (one has 1.234,56, the other 1,234.56)."""

    def __init__(self, tables: list[Table]) -> None:
        self.tables, self.many, self.columns, self.rows = tables, len(tables) > 1, list(tables[0].columns), tables[0].rows
        self.source = [{i: i for i in range(len(self.columns))}]
        if not self.many:
            return
        for t in tables[1:]:
            mine: dict = {}
            for i, c in enumerate(t.columns):
                j = next((n for n, x in enumerate(self.columns) if x == c and n not in mine), None)
                j = next((n for n, x in enumerate(self.columns) if x.lower() == c.lower() and n not in mine), None) if j is None else j
                if j is None:
                    self.columns.append(c)
                    j = len(self.columns) - 1
                mine[j] = i
            self.source.append(mine)
        wide = len(self.columns)
        self.rows = [[*(r[at[j]] if j in at else "" for j in range(wide)), t.name, n] for n, (t, at) in enumerate(zip(tables, self.source)) for r in t.rows]
        self.columns.append("from" if "from" not in (c.lower() for c in self.columns) else "from file")

    def at(self, name: str) -> int:
        if name in self.columns:
            return self.columns.index(name)
        low = [c.lower() for c in self.columns]
        if str(name).lower() not in low:
            raise ValueError(f"there is no column {name!r}; there are: {', '.join(self.columns)}")
        return low.index(str(name).lower())

    def reader(self, r, i: int) -> Reader:
        n = r[-1] if self.many else 0
        j = self.source[n].get(i)
        return self.tables[n].reader(j) if j is not None else NONE

    def readers(self, i: int) -> list[Reader]:
        return [t.reader(at[i]) for t, at in zip(self.tables, self.source) if i in at]

    def number(self, r, i: int) -> float | None:
        return self.reader(r, i).number(r[i])

    def when(self, r, i: int):
        return self.reader(r, i).when(r[i])

    def show(self, r) -> str:
        return _row(r[:-1] if self.many else r)


NONE = Reader([])


# ---------- which rows ----------
def _together(where: list[dict]) -> list[list[dict]]:
    """Two wishes for one column (date is 2026-10, date is 2026-11) mean one of them; all others must hold together."""
    out: list[list[dict]] = []
    for w in where:
        old = next((g for g in out if g[0]["column"].lower() == w["column"].lower() and {(x.get("test") or "is") for x in (*g, w)} <= {"is", "contains"}), None)
        old.append(w) if old else out.append([w])
    return out


def _test(reader: Reader, test: str, want: str, lost: Counter):
    """One wish as a question to one value: value -> does it hold?"""
    want = str(want if want is not None else "")
    if test == "is empty":
        return lambda v: not str(v).strip()
    if test == "is not empty":
        return lambda v: bool(str(v).strip())
    if test not in TESTS:
        raise ValueError(f"test must be one of: {', '.join(TESTS)}")
    options = [want]
    if "|" in want and not any(norm(want) == norm(x) for x in reader.texts if "|" in x):      # unless that sign belongs to the value itself
        options = [w for w in want.split("|") if w.strip()] or [""]
    if test in ("more than", "less than", "at least", "at most"):
        if len(options) > 1:
            raise ValueError(f"{test} needs one value, not {want!r}")
        limits, figure = span(want.strip(), reader.day_first), reader.number(want.strip())
        if limits is None and figure is None:
            raise ValueError(f"{test} needs a number or a date, not {want!r}")

        def compared(v) -> bool:
            d = reader.when(v) if limits else None
            if d is not None:
                return d >= limits[1] if test == "more than" else d < limits[0] if test == "less than" else d >= limits[0] if test == "at least" else d < limits[1]
            x = reader.number(v) if figure is not None else None
            if x is None:
                lost[_cell(v, 40)] += 1
                return False
            same = math.isclose(x, figure, rel_tol=1e-12)
            return x > figure and not same if test == "more than" else x < figure and not same if test == "less than" else x > figure or same if test == "at least" else x < figure or same
        return compared
    ways = [(norm(w), reader.number(w.strip()), span(w.strip(), reader.day_first)) for w in options]
    exact = test in ("is", "is not")

    def fits(v) -> bool:
        text = norm(v)
        for w, figure, limits in ways:
            if text == w or not exact and w and w in text:
                return True
            if limits and (d := reader.when(v)) is not None and limits[0] <= d < limits[1]:
                return True
            if exact and figure is not None and (x := reader.number(v)) is not None and math.isclose(x, figure, rel_tol=1e-12):
                return True
        return False
    return fits if test in ("is", "contains") else lambda v: not fits(v)


def _filter(view: View, rows: list, wishes: list[dict], lost: Counter) -> list[list[bool]]:
    """For each row: which of these wishes (all about one column) hold."""
    i, out, known = view.at(wishes[0]["column"]), [], {}
    for r in rows:
        v, n = r[i], r[-1] if view.many else 0
        key = (n, v.__class__, v)
        if key not in known:
            before = lost.copy()
            tests = known.get(n) or known.setdefault(n, [_test(view.reader(r, i), w.get("test") or "is", w.get("value") or "", lost) for w in wishes])
            answer = [t(v) for t in tests]
            known[key] = answer, next(iter(lost - before), None)
            lost.clear()
            lost.update(before)
        answer, bad = known[key]
        if bad is not None:
            lost[bad] += 1
        out.append(answer)
    return out


def _examples(rows: list, i: int, wishes: list[dict]) -> str:
    """What the column holds, nearest to what was looked for first: among 500 shops the twelve biggest help nobody."""
    there = Counter(_cell(r[i], 60) for r in rows)
    want = [norm(w) for x in wishes for w in str(x.get("value") or "").split("|") if w.strip()]
    near = [v for v in list(there)[:20000] if v and any(w[:4] in norm(v) or norm(v) in w for w in want)][:200]
    near = sorted(near, key=lambda v: -max(difflib.SequenceMatcher(None, w, norm(v)).ratio() for w in want))[:5] if len(there) > 12 else []
    return "; ".join(v or "(empty)" for v in dict.fromkeys([*near, *(v for v, _n in there.most_common(12))]))


def _linked(view: View, kept: list, where: list[dict], what: str, column: str, times: str) -> list[str]:
    """What a list with its customers does not show by itself: how many customers these are, that those without an order are missing, and what stands there more than once."""
    one_, many, name, k, i = view.tables[0].link
    wide, key = len(many.columns), lambda v: norm(int(v) if isinstance(v, float) and v.is_integer() else v)      # noqa: E731
    mine = lambda c: view.at(c) >= wide      # noqa: E731
    here = {key(r[i]) for r in kept if str(r[wide + k]).strip()}
    out = [f"these rows belong to {len(here)} different {name}"]
    about = _together([w for w in where if mine(w["column"])])
    if len(about) == len(_together(where)):           # only wishes about the customer himself: the app can say how many there are at all
        having, all_ = {key(r[i]) for r in view.rows}, one_.rows
        for g in about:
            own = View([Table(one_.name, view.columns[wide:], one_.rows, european=one_.european)])
            narrow = _narrow(holds := _filter(own, all_, g, Counter()), g)
            all_ = [r for r, h in zip(all_, holds) if (all(h) if narrow else any(h))]
        without = sum(key(r[k]) not in having for r in all_)
        out[0] += f"; in the table {one_.name} there are {len(all_)}" + (" like that" if about else "") + (f": {without} of them have no row in {many.name}, so they are not in this count" if without else "")
    else:
        out[0] += f"; {name} without such a row are not in this count (how many there are at all: count the table {one_.name})"
    lost = sum(not str(r[wide + k]).strip() for r in kept)
    if lost:
        out.append(f"{lost} of these rows belong to nobody in {one_.name}")
    if what in ("sum", "average") and column and mine(column) and not (times and not mine(times)) and len(here) < len(kept):
        c = view.at(column)
        once = [v for r in {key(r[i]): r for r in kept if key(r[i]) in here}.values() if (v := view.number(r, c)) is not None]
        total = math.fsum(once) / (len(once) or 1) if what == "average" else math.fsum(once)
        out.append(f"careful: {column} stands once in {one_.name}, but here in every row that belongs to it. With each of the {name} taken only once, the {what} is {_plain(total)}")
    return out


def _narrow(holds: list, wishes: list[dict]) -> bool:
    """Both at once: "is 2026" and "is 2026-10" can be, "is 2026-10" and "is 2026-11" never."""
    return len(wishes) > 1 and all((w.get("test") or "is") == "is" for w in wishes) and any(all(h) for h in holds)


# ---------- one count ----------
class Groups:
    """Rows by the values of a column. rewe, REWE and "Rewe " are one shop, and it is said."""

    def __init__(self, view: View, rows: list, i: int, part: str) -> None:
        self.rows, spelled, self.none = {}, {}, 0
        known: dict = {}                              # what is written (and in which list) -> its group, and how it is spelled
        for r in rows:
            v = (r[i].__class__, r[i], r[-1] if view.many else 0)
            if v in known:
                known[v][0].append(r)
                known[v][1][known[v][2]] += 1
                continue
            if part:
                d = view.when(r, i)
                key = text = "(no date)" if d is None else {"year": f"{d:%Y}", "month": f"{d:%Y-%m}", "day": f"{d:%Y-%m-%d}", "weekday": WEEK[d.weekday()]}[part]
            else:
                text = " ".join(str(r[i]).split())
                key = norm(text)
            known[v] = self.rows.setdefault(key, []), spelled.setdefault(key, Counter()), text
            known[v][0].append(r)
            known[v][1][text] += 1
        self.name = {k: v.most_common(1)[0][0] or "(empty)" for k, v in spelled.items()}
        ways = [list(v) for v in spelled.values() if len(v) > 1]
        self.said = [f"counted as one: {'; '.join(' = '.join(w[:4]) for w in ways[:4])}" + (f" and {len(ways) - 4} more like that" if len(ways) > 4 else "")] if ways else []


def _doubts(view: View, i: int, dates: bool) -> list[str]:
    return [f"careful with {view.columns[i]}: {d}" for d in dict.fromkeys(r.date_doubt if dates else r.number_doubt for r in view.readers(i)) if d]


def count(tables: list[Table], what: str, column: str = "", times: str = "", where=(), group: str = "", part: str = "", most: int = 10) -> str:
    """The result in words, with everything one needs to see whether it is right: which rows, how many, what could not be read. Raises ValueError with what is wrong with the wish."""
    if what not in WHAT:
        raise ValueError(f"what must be one of: {', '.join(WHAT)}")
    if not tables:
        raise ValueError("over: which table? None was named")
    where = [w for w in where or () if w.get("column")]
    tables, dropped = belong(tables, [x for x in (column if what not in ("count", "show") else "", times, group, *(w["column"] for w in where)) if x])
    view = View(tables)
    columns, at = view.columns, view.at
    if what in ("sum", "average", "biggest", "smallest", "different values") and not column:
        raise ValueError(f"{what} of which column? There are: {', '.join(columns)}")
    if times and times.lower() == column.lower():
        raise ValueError(f"times is the same column as column: that would be {column} x {column}. times is another column, or \"\"")
    col, factor = at(column) if column and (what not in ("count", "show") or column.lower() in [c.lower() for c in columns]) else -1, at(times) if times and what not in ("count", "show", "different values") else -1
    careful = [f"{t.name}: {x}" if len(tables) > 1 else x for t in tables for x in t.said]
    kept, said = view.rows, []
    for same in _together(where):
        i, before, lost = at(same[0]["column"]), kept, Counter()
        holds = _filter(view, kept, same, lost)
        narrow = _narrow(holds, same)
        every = sum(all(h) for h in holds) if len(same) > 1 else 0
        kept = [r for r, h in zip(kept, holds) if (all(h) if narrow else any(h))]
        said.append((" and " if narrow else " or ").join(f"{columns[i]} {w.get('test') or 'is'} {w.get('value') or ''}".strip() for w in same) + (f" (all of these at once: {every} rows)" if every and not narrow else ""))
        if lost:
            careful.append(f"careful: {sum(lost.values())} rows were not taken, because their {columns[i]} is neither a number nor a date that can be read: {'; '.join(v or '(empty)' for v in list(lost)[:4])}")
        if any(span(str(w.get("value") or "").strip()) for w in same) and any(r.when(x) for r in view.readers(i) for x in list(r.texts)[:20]):
            careful += _doubts(view, i, True)
        elif same[0].get("test") in ("more than", "less than", "at least", "at most"):
            careful += _doubts(view, i, False)
        if not kept:
            zero = f"0 rows: none where {' and '.join(said)}. The column {columns[i]} holds, for example: {_examples(before, i, same)}"
            return "\n".join([zero, *dropped, *careful, *(_linked(view, [], where, what, column, times) if tables[0].link and len(tables) == 1 else [])])
    out = [f"counted over: {', '.join(dict.fromkeys(t.name for t in tables))}: {len(view.rows)} rows" + (f", of these {len(kept)} where {' and '.join(said)}" if said else ""), *dropped]
    if tables[0].link and len(tables) == 1:
        out += _linked(view, kept, where, what, column, times)
    name = f"{columns[col]}" + (f" x {columns[factor]}" if factor >= 0 else "") if col >= 0 else "rows"

    def value(r):
        v = view.number(r, col)
        if v is not None and factor >= 0:
            f = view.number(r, factor)
            v = None if f is None else v * f
        return v
    if part and not group and what in ("count", "sum", "average"):      # "per month" without saying of what: there is only one date
        days = [c for n, c in enumerate(columns[:-1] if view.many else columns) if any(view.when(r, n) for r in kept[:30])]
        group = days[0] if len(days) == 1 else ""
    g = at(group) if group else -1
    if part and g >= 0 and not any(view.when(r, g) for r in kept):
        part = ""                                     # it is no date: by its values, then
    groups = Groups(view, kept, g, part) if g >= 0 else None
    if g >= 0:
        careful += [*groups.said, *(_doubts(view, g, True) if part else [])]
    heading = f"by {group}{' (' + part + ')' if part else ''}, {len(groups.rows)} groups:" if groups else ""
    if what in ("sum", "average", "biggest", "smallest"):
        careful += [d for i in (col, factor) if i >= 0 for d in _doubts(view, i, False)]
    if what in ("count", "sum", "average"):
        def one(some) -> tuple[float, str, int]:
            if what == "count":
                return len(some), str(len(some)), 0
            values = [value(r) for r in some]
            good = [v for v in values if v is not None]
            total = math.fsum(good) / (len(good) or 1) if what == "average" else math.fsum(good)
            return total, _plain(total) if good else "no number", len(values) - len(good)
        total, text, lost = one(kept)
        if what != "count" and lost == len(kept):
            raise ValueError(f"the column {columns[col]} holds no numbers" + (f" (for example {str(kept[0][col])[:40]!r})" if kept else "") + f"; there are: {', '.join(columns)}")
        out.append(f"{what} of {name}: {text}")
        if what != "count":
            out += _extra(view, kept, col, factor, what, value, total)
        elif col >= 0 and kept:
            filled = [norm(r[col]) for r in kept if str(r[col]).strip()]
            out.append(f"{len(filled)} of them have a {columns[col]}, {len(set(filled))} different ones")
        if lost:
            out.append(f"left out: {lost} rows whose {name} is no number, for example: " + "; ".join(view.show(r) for r in kept if value(r) is None)[:300])
        if groups:
            done = [(k, one(v)) for k, v in groups.rows.items()]
            minus = all(x[1][0] <= 0 for x in done)
            ranked = sorted(done, key=(lambda x: WEEK.index(x[0]) if x[0] in WEEK else 9) if part == "weekday" else (lambda x: x[0]) if part else (lambda x: x[1][0] if minus else -x[1][0]))
            out += [heading, *(f"  {groups.name[k]}: {t[1]}" for k, t in ranked[:60])] + ([f"  and {len(ranked) - 60} more"] if len(ranked) > 60 else [])
    elif what in ("biggest", "smallest"):
        dated = sum(view.when(r, col) is not None for r in kept) > sum(view.number(r, col) is not None for r in kept)
        key = (lambda r: (d - EPOCH).total_seconds() if (d := view.when(r, col)) else None) if dated else value
        keyed = [(x, r) for r in kept if (x := key(r)) is not None]
        if not keyed:
            raise ValueError(f"the column {columns[col]} holds neither numbers nor dates; there are: {', '.join(columns)}")
        careful += _doubts(view, col, True) if dated else []
        good = sorted(keyed, key=lambda x: x[0], reverse=what == "biggest")
        ties = sum(x == good[0][0] for x, _r in good)
        out += [f"the {what} {name} first" + (f" ({ties} rows share the first place)" if ties > 1 else "") + ":", f"  ({' | '.join(columns)})", *("  " + view.show(r) for _x, r in good[:max(3, most)])]
        if len(keyed) < len(kept):
            out.append(f"left out: {len(kept) - len(keyed)} rows whose {name} can not be read, for example: " + "; ".join(view.show(r) for r in kept if key(r) is None)[:300])
        if groups:
            best = {k: max(xs) if what == "biggest" else min(xs) for k, v in groups.rows.items() if (xs := [(x, n) for n, r in enumerate(v) if (x := key(r)) is not None])}
            ranked = sorted(best, key=lambda k: best[k][0], reverse=what == "biggest")
            out += [f"the {what} {name} of each, {heading}", *(f"  {groups.name[k]}: {view.show(groups.rows[k][best[k][1]])}" for k in ranked[:40])] + ([f"  and {len(ranked) - 40} more"] if len(ranked) > 40 else [])
        return "\n".join([*out, *dict.fromkeys(careful)])
    elif what == "different values":
        if groups and g != col:
            out.append(heading)
            for k, some in list(groups.rows.items())[:40]:
                there = Counter(_cell(r[col]) for r in some)
                out.append(f"  {groups.name[k]}: " + "; ".join(f"{v or '(empty)'} ({n}x)" for v, n in there.most_common(15)) + (f"; and {len(there) - 15} more" if len(there) > 15 else ""))
            out += [f"  and {len(groups.rows) - 40} more"] if len(groups.rows) > 40 else []
        else:
            own = Groups(view, kept, col, part if any(view.when(r, col) for r in kept) else "")
            careful += [x for x in own.said if x not in careful]
            there = sorted(((own.name[k], len(v)) for k, v in own.rows.items()), key=lambda x: -x[1])
            out += [f"{len(there)} different values of {name}, the most frequent first:", *(f"  {v}: {n}x" for v, n in there[:max(40, most)])] + ([f"  and {len(there) - max(40, most)} more"] if len(there) > max(40, most) else [])
        return "\n".join([*out, *dict.fromkeys(careful)])
    if what == "count" and len(tables) > 1 and not group:
        per = Counter(tables[r[-1]].name for r in kept)
        out += ["in each:", *(f"  {t.name}: {per[t.name]}" for t in tables[:60])]
    if what == "count" and len(columns) == 1 and len(kept) > 1:
        out += ["the most frequent:", *(f"  {v or '(empty)'}: {n}x" for v, n in Counter(_cell(r[0]) for r in kept).most_common(10))]
    out += dict.fromkeys(careful)
    many = 60 if what == "show" else 6
    if kept:
        out += [("the rows" if len(kept) <= many else f"the first {many} of these rows") + f" ({' | '.join(columns)}):", *("  " + view.show(r) for r in kept[:many])]
    return "\n".join(out)


def _extra(view: View, kept: list, col: int, factor: int, what: str, value, total: float) -> list[str]:
    """What a sum does not say by itself: hours, several currencies in one column, and what it would be when the unclear numbers are meant the other way."""
    out, readers = [], view.readers(col)
    if any(r.clock for r in readers) and factor < 0:
        minutes = round(abs(total) * 60)
        out.append(f"(read as hours:minutes, so this is in hours; {'-' if total < 0 else ''}{minutes // 60}:{minutes % 60:02})")
    if len({u for r in readers for u in r.units if u}) > 1:
        by: dict = {}
        for r in kept:
            if (v := value(r)) is not None:
                by.setdefault((parts(r[col]) or ("", False, ""))[2] or "without a unit", []).append(v)
        if len(by) > 1:
            out.append("careful: different units stand in this column, they can not be added up: " + "; ".join(f"{u}: {_plain(math.fsum(v) / (len(v) if what == 'average' else 1))}" for u, v in by.items()))
    doubt = [r for r in readers if r.number_doubt]
    if doubt and factor < 0:
        other = {id(r): r.flip() for r in doubt}
        values = [x for r in kept if (x := (other.get(id(view.reader(r, col))) or view.reader(r, col)).number(r[col])) is not None]
        if values and not math.isclose(turned := math.fsum(values) / (len(values) if what == "average" else 1), total):
            out.append(f"careful: read the other way it would be {_plain(turned)}")
    return out


def compare(a: Table, b: Table, column_a: str, column_b: str) -> str:
    """What stands in one list and not in the other."""
    def values(t: Table, c: str) -> tuple[dict, int, int]:
        i = View([t]).at(c)
        rows = [r for r in t.rows if str(r[i]).strip()]
        return {norm(r[i]): r for r in reversed(rows)}, len(t.rows) - len(rows), len(rows)
    (x, none_x, all_x), (y, none_y, all_y) = values(a, column_a), values(b, column_b)
    only = lambda p, q, t: [f"only in {t.name}: {len(p.keys() - q.keys())}", *(["  " + " | ".join(_cell(v, 60) for v in p[k]) for k in reversed(p) if k not in q][:60]), *([f"  and {len(p.keys() - q.keys()) - 60} more"] if len(p.keys() - q.keys()) > 60 else [])]   # noqa: E731
    more = [f"{t.name}: " + ", ".join([*([f"{n} rows with an empty {c}"] if n else []), *([f"{full - len(v)} rows whose {c} stands there more than once"] if full > len(v) else [])]) for t, c, v, n, full in ((a, column_a, x, none_x, all_x), (b, column_b, y, none_y, all_y)) if n or full > len(v)]
    return "\n".join([f"compared by {column_a} / {column_b}: different values, each counted once", f"in both: {len(x.keys() & y.keys())}", *more, *only(x, y, a), *only(y, x, b), *a.said, *b.said])


# ---------- reckoning ----------
_OPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b, ast.FloorDiv: lambda a, b: a // b}
_CALLS = {"round": round, "min": min, "max": max, "abs": abs, "sqrt": math.sqrt, "log": math.log, "log10": math.log10, "exp": math.exp, "ceil": math.ceil, "floor": math.floor, "sum": lambda *a: math.fsum(a)}


def _figure(x: float) -> str:
    """Small ones keep their figures: a factor of 1.0033 is not 1.00."""
    return _plain(x) if abs(x) >= 100 or x == round(x) else f"{x:.2f}" if abs(x * 100 - round(x * 100)) < 1e-9 else f"{x:.4f}" if abs(x) >= 1 else f"{x:.6g}"


def reckon(steps: list[dict]) -> str:
    """Formulas, one after the other, each with a name the next ones may use. Numbers and + - * / ** only: nothing else can run here."""
    known: dict = {}
    names: dict = {}

    def go(e):
        if isinstance(e, ast.Expression):
            return go(e.body)
        if isinstance(e, ast.Constant) and isinstance(e.value, (int, float)) and not isinstance(e.value, bool):
            return e.value
        if isinstance(e, ast.Name):
            if e.id.lower() not in known:
                raise ValueError(f"{e.id} is not known: give it a line of its own before it is used")
            return known[e.id.lower()]
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, (ast.USub, ast.UAdd)):
            return -go(e.operand) if isinstance(e.op, ast.USub) else go(e.operand)
        if isinstance(e, ast.BinOp):
            a, b = go(e.left), go(e.right)
            if isinstance(e.op, ast.Pow):
                if abs(b) > 2000 or abs(a) > 1e9:
                    raise ValueError("this power is too big")
                return a ** b
            if isinstance(e.op, ast.Mod):             # 80 * 15 % 100 would be a remainder, and nobody means that
                raise ValueError("% is not known: 15 % is 15/100")
            if type(e.op) in _OPS:
                return _OPS[type(e.op)](a, b)
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in _CALLS and not e.keywords:
            return _CALLS[e.func.id](*(go(x) for x in e.args))
        raise ValueError("only numbers, names of lines before, + - * / ** and round, min, max, sqrt, log, ceil, floor")
    out = []
    for step in steps:
        name, formula = re.sub(r"\W+", "_", str(step.get("name") or "").strip()).strip("_") or f"line_{len(out) + 1}", str(step.get("formula") or "").replace("^", "**").replace("×", "*").replace("÷", "/")
        if len(formula) > 1000:
            raise ValueError(f"{name}: the formula is too long, take several lines")
        for raw, plain in sorted(names.items(), key=lambda x: -len(x[0])):      # "monthly rate" is the line monthly_rate
            formula = formula.replace(raw, plain)
        if re.search(r"\d,\d", formula):
            if re.search(r"[A-Za-z]\(", formula) or not re.search(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])", formula):
                raise ValueError(f"{name} = {formula}: a comma inside a number can be read in two ways: write 1200 and 12.5, and a space behind a comma between two numbers")
            formula = re.sub(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])", lambda m: m[0].replace(",", ""), formula)
        try:
            value = go(ast.parse(formula.strip(), mode="eval"))
        except (SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError, MemoryError) as exc:
            raise ValueError(f"{name} = {formula}: {exc}") from None
        if isinstance(value, complex):
            raise ValueError(f"{name} = {formula}: that has no real result")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"{name} = {formula}: the result is too big")
        known[name.lower()] = value
        if " " in str(step.get("name") or "").strip():
            names[str(step["name"]).strip()] = name
        out.append(f"{name} = {formula} = {_figure(value)}")
    if not out:
        raise ValueError("no formula")
    return "\n".join(out)
