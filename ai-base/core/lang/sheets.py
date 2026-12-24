"""A FILE AS TABLES: a list (csv, tsv, separated text), the sheets of an Excel file, the tables of a database, a JSON list, the lines or the words of a text, the files of a folder; and lists that belong together as one.
What the app had to assume or leave out while reading (a sum row, a title, a row that can not be read) stands in Table.said, and every count repeats it."""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import sys
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

from . import peek, values
from .values import moment, norm, number

MOST = 2_000_000                                      # rows that are read at most
FOLDER = "the files of the folder"
SUMS = re.compile(r"\W*(?:(?:grand|sub|over ?all|sum)?[ -]?totals?|sums?|summen?|gesamt(?:summe|betrag)?|zwischensumme|insgesamt|total g[eé]n[eé]ral|totale|(?:the )?(?:average|mean)|durchschnitt|mittelwert|ø)\b[^|]{0,30}", re.I)


class Table:
    def __init__(self, name: str, columns: list[str], rows: list[list], note: str = "", said=(), european: bool | None = None) -> None:
        self.name, self.columns, self.rows, self.note, self.said, self.european = name, columns, rows, note, list(said), european
        self.link = None                              # two lists as one (joined): (the one that is pointed at, the one that points, its short name, column in the one, column in the other)
        self._readers: dict = {}

    def reader(self, i: int) -> values.Reader:
        if i not in self._readers:
            mine = [r[i] for r in self.rows]
            got = values.Reader(mine, self.european)
            if got.number_doubt or got.date_doubt:    # the other columns were written by the same program
                others = [values.Reader([r[j] for r in self.rows[:3000]]) for j in range(len(self.columns)) if j != i]
                numbers, dates = {o.written for o in others if o.written}, {o.dated for o in others if o.dated}
                if len(numbers) == 1 or len(dates) == 1:
                    got = values.Reader(mine, "comma" in numbers if len(numbers) == 1 else self.european, "comma" in numbers if len(numbers) == 1 else None, dates == {"day first"} if len(dates) == 1 else None)
            self._readers[i] = got
        return self._readers[i]

    def head(self, most: int = 4) -> str:
        """What the model sees of it: the columns and a few rows."""
        cut = lambda v: " ".join(str(v).split())[:60]   # noqa: E731
        return f"table {self.name} ({len(self.rows)} rows{self.note}), columns: {' | '.join(self.columns)}\n" + "\n".join("  " + " | ".join(cut(v) for v in r) for r in self.rows[:most])


# ---------- rows as a table ----------
def _names(row: list) -> list[str]:
    """Every column gets a name of its own, also when two are called the same (big and small letters count as the same)."""
    out: list[str] = []
    for i, x in enumerate(row, 1):
        name = plain = " ".join(str(x).split()) or f"column {i}"
        n = 1
        while name.lower() in {o.lower() for o in out}:
            n += 1
            name = f"{plain} {n}"
        out.append(name)
    return out


def _filled(row) -> int:
    return sum(1 for x in row if str(x).strip())


def _plain_text(x) -> bool:
    return not str(x).strip() or number(x) is None and moment(x) is None


def _is_head(first: list, rest: list[list]) -> bool:
    """Are these the names of the columns?"""
    texts = [str(x).strip() for x in first if str(x).strip()]
    if not texts or len({t.lower() for t in texts}) < len(texts) and any(not _plain_text(t) for t in texts):
        return False
    figures = [t for t in texts if not _plain_text(t)]
    if figures:                                       # Shop | 2024 | 2025: years and running numbers are names too, when something else stands below them
        years = all(re.fullmatch(r"(?:19|20)\d\d", t) for t in figures) or figures == [str(i) for i in range(int(figures[0]) if figures[0].isdigit() else -1, len(figures) + int(figures[0] if figures[0].isdigit() else 0))] and len(figures) > 2
        return years and len(figures) < len(texts) and len(figures) > 1 and bool(rest) and not any(str(x).strip() in figures for r in rest[:20] for x in r)
    if not rest or any(not _plain_text(x) for r in rest[:20] for x in r):
        return True
    return not {norm(t) for t in texts} & {norm(x) for r in rest[:200] for x in r if str(x).strip()}


def table_of(name: str, rows: list[list], european: bool | None = None, said=()) -> Table | None:
    """Rows as they stand in the file: titles before the table, notes behind it and sum rows inside it are taken out, and it is said."""
    said, rows = list(said), [r for r in rows if _filled(r)]
    if not rows:
        return None
    if len(rows) > MOST:
        said.append(f"careful: only the first {MOST} rows were read")
        rows = rows[:MOST]
    sample = rows if len(rows) <= 400 else [*rows[:200], *rows[-200:]]
    ends = Counter(max(i for i, x in enumerate(r, 1) if str(x).strip()) for r in sample)
    usual = max((w for w, n in ends.items() if n >= .3 * len(sample)), default=max(ends))      # how wide it is, without the empty ends
    raw = Counter(len(r) for r in sample).most_common(1)[0][0]
    top = 0
    while top < min(40, len(rows) - 1) and usual > 1 and _filled(rows[top]) <= max(1, usual // 2) and (len(rows[top]) < raw or _filled(rows[top]) == 1 and _plain_text(next(x for x in rows[top] if str(x).strip())) and _filled(rows[top + 1]) != 1 and not any(str(x).strip() for x in rows[top][1:])):
        top += 1                                      # a title, an account number
    if top and not _is_head(rows[top], rows[top + 1:]) and len(rows[0]) >= raw:
        top = 0                                       # no names follow: these are rows with empty cells, not titles
    if top:
        said.append(f"not counted: {top} lines above the table ({'; '.join(' '.join(str(x) for x in r if str(x).strip())[:60] for r in rows[:min(top, 3)])})")
    rows, low = rows[top:], len(rows) - top
    while low > 2 and usual > 2 and _filled(rows[low - 1]) == 1 and len(rows[low - 1]) < raw:
        low -= 1                                      # "printed on ..." below the table
    if low < len(rows):
        said.append(f"not counted: {len(rows) - low} lines below the table ({'; '.join(' '.join(str(x) for x in r if str(x).strip())[:60] for r in rows[low:low + 3])})")
        rows = rows[:low]
    named = _is_head(rows[0], rows[1:])
    wide = max(max(len(r) for r in rows), 1)
    while wide > 1 and wide > len(rows[0]) - (0 if named and str(rows[0][-1]).strip() else 1) and not any(len(r) >= wide and str(r[wide - 1]).strip() for r in rows):
        wide -= 1                                     # a separator at the end of each line makes no column
    rows = [r if len(r) == wide else [*r, *[""] * (wide - len(r))][:wide] for r in rows]
    if named:
        columns, body = _names(rows[0]), rows[1:]
        if body and len(body) > 0 and wide > 1 and all(_plain_text(x) for r in body[:20] for x in r):
            said.append(f"the first line ({' | '.join(columns)[:80]}) was taken as the names of the columns, not as a row")
    else:
        columns, body = [f"column {i}" for i in range(1, wide + 1)], rows
    table = Table(name, columns, body, "", said, european)
    return _without_sums(table)


def _without_sums(t: Table) -> Table:
    """A row "Total" is no row: with it everything would count twice. Only what really is the sum (or the average) of the rows above it goes; a shop may be called Total."""
    marks = [n for n, r in enumerate(t.rows) if any(isinstance(x, str) and x and SUMS.fullmatch(x) for x in r)]
    last = len(t.rows) - 1
    if last > 2 and last not in marks and _filled(t.rows[last]) < _filled(t.rows[last - 1]) and _filled(t.rows[last]) <= max(1, len(t.columns) // 2) and not str(t.rows[last][0]).strip():
        marks.append(last)                            # nothing but figures below the columns
    if not marks or len(marks) > max(5, len(t.rows) // 2):
        return t
    figures = [i for i in range(len(t.columns)) if any(t.reader(i).number(t.rows[n][i]) is not None for n in marks)]
    all_, part, gone, group, times = {i: 0.0 for i in figures}, {i: 0.0 for i in figures}, set(), 0, {i: 0 for i in figures}
    near = lambda a, b: abs(a - b) <= max(.011, abs(b) * 1e-6)   # noqa: E731
    marked = set(marks)
    for n, r in enumerate(t.rows):
        if n in marked and n:
            hits = tries = 0
            for i in figures:
                x = t.reader(i).number(r[i])
                if x is None:
                    continue
                tries += 1
                hits += near(x, all_[i]) or group > 0 and near(x, part[i]) or times[i] > 1 and near(x, all_[i] / times[i])
            if hits and (hits * 2 >= tries or hits >= 2):
                gone.add(n)
                part, group = {i: 0.0 for i in figures}, 0
                continue
        for i in figures:
            x = t.reader(i).number(r[i])
            if x is not None:
                all_[i] += x
                part[i] += x
                times[i] += 1
        group += 1
    left = [n for n in marks if n not in gone]
    show = lambda n: " | ".join(" ".join(str(x).split())[:40] for x in t.rows[n] if str(x).strip())   # noqa: E731
    said = list(t.said)
    if gone:
        said.append(f"not counted: {len(gone)} rows that only add up the others: {'; '.join(show(n) for n in sorted(gone)[:3])}")
    if left and len(left) <= 3 and any(_filled(t.rows[n]) < len(t.columns) or n == last for n in left):
        said.append(f"careful: this looks like a sum row, but it is not the sum of the rows above it, so it was counted as a row: {'; '.join(show(n) for n in left)}")
    return Table(t.name, t.columns, [r for n, r in enumerate(t.rows) if n not in gone] if gone else t.rows, t.note, said, t.european)


# ---------- the kinds of files ----------
def _sign(rows_of, lines: int) -> str:
    best, sign = 0.0, ""
    for c in (";", "\t", "|", ","):
        counts = Counter(len(r) for r in rows_of(c) if _filled(r))
        wide, times = max(counts.items(), key=lambda x: (x[1], x[0])) if counts else (1, 0)
        near = sum(n for w, n in counts.items() if w > 1)
        if wide > 1 and times >= max(2, sum(counts.values()) * .6) or wide > 1 and near >= max(2, sum(counts.values()) * .9) or lines == 1 and wide > 2:
            if c != "," and near >= .9 * sum(counts.values()):
                return c                              # a comma beside it belongs to the numbers
            if times * 100 + wide > best:
                best, sign = times * 100 + wide, c
    return sign


def _csv(name: str, text: str, sure: bool = False) -> list[Table]:
    csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))
    m = re.match(r"\s*\"?sep=(.)\"?\s*\n", text, re.I)
    text = text[m.end():] if m else text
    begin = "\n".join(text[:200_000].splitlines()[:400])
    some = [x for x in begin.split("\n") if x.strip()]
    if not some:
        return []
    more = {"skipinitialspace": bool(re.search(r"[;,|\t] +\"", begin))}
    sign = m[1] if m else _sign(lambda c: csv.reader(io.StringIO(begin), delimiter=c, **more), len(some)) or _sign(lambda c: csv.reader(some, delimiter=c, quoting=csv.QUOTE_NONE), len(some))
    if not sign:
        table = table_of(name, [[x.strip().strip('"')] for x in text.splitlines()]) if sure else None      # a list with one column
        return [table] if table else []
    said, same = [], {}
    keep = lambda r: [same.setdefault(x, x) for x in r]      # noqa: E731  # the same shop a thousand times is one text in memory
    rows = [keep(r) for r in csv.reader(io.StringIO(text, newline=""), delimiter=sign, **more)]
    if any(x.count("\n") > 3 and x.count(sign) > 3 for r in rows for x in r if len(x) > 40):
        rows = [r for r in csv.reader(io.StringIO(text), delimiter=sign, quoting=csv.QUOTE_NONE)]
        said.append("careful: a quote sign in it is left open; it was read as if quote signs were plain text")
    table = table_of(name, rows, True if sign == ";" else None, said)
    return [table] if table else []


def _json(name: str, text: str) -> list[Table]:
    out: list[Table] = []

    def flat(d: dict, deep: int = 0) -> dict:
        """customer: {city: ..} becomes customer.city."""
        row: dict = {}
        for k, v in d.items():
            if isinstance(v, dict) and v and deep < 3:
                row.update({f"{k}.{a}": b for a, b in flat(v, deep + 1).items()})
            else:
                row[str(k)] = "" if v is None else v
        return row

    def rows_of(title: str, items: list, deep: int, said=()) -> None:
        good = [flat(x) for x in items if isinstance(x, dict)]
        said = [*said, *([f"careful: {len(items) - len(good)} entries of the list are written in another way and were left out"] if len(good) < len(items) else [])]
        columns = list(dict.fromkeys(k for x in good for k in x))
        lists = [c for c in columns if any(isinstance(x.get(c), list) and any(isinstance(y, dict) for y in x[c]) for x in good)]
        plain = lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v   # noqa: E731
        whole = Table(title, columns, [[plain(x.get(c, "")) for c in columns] for x in good], said=said)
        out.append(whole)
        for c in lists[:6] if deep < 3 else ():       # an order with its items: each item a row, with the order it belongs to
            mine, short = [k for k in columns if k not in lists], re.sub(r"\.\w+$", "", title.split("#")[-1].split("/")[-1])
            items_ = [(n, flat(y)) for n, x in enumerate(good) for y in (x.get(c) if isinstance(x.get(c), list) else []) if isinstance(y, dict)]
            inner = list(dict.fromkeys(k for _n, y in items_ for k in y))
            child = Table(f"{title}#{c}", inner, [[plain(y.get(k, "")) for k in inner] for _n, y in items_])
            both = Table(f"{title}#{c}", [*inner, *(f"{short}.{k}" for k in mine), f"{short}.no."], [[*r, *(plain(good[n].get(k, "")) for k in mine), n + 1] for r, (n, _y) in zip(child.rows, items_)])
            both.link = (Table(title, [*mine, "no."], [[*(plain(x.get(k, "")) for k in mine), n] for n, x in enumerate(good, 1)]), child, short, len(mine), len(inner) + len(mine))
            out.append(both)

    def add(title: str, value, deep: int = 0, said=()) -> None:
        if isinstance(value, dict) and len(value) > 1 and all(isinstance(v, dict) for v in value.values()) and len({tuple(sorted(v)) for v in value.values()}) <= max(2, len(value) // 2):
            value = [{"key": k, **v} for k, v in value.items()]
        if isinstance(value, list) and value and sum(isinstance(x, dict) for x in value) * 2 >= len(value):
            rows_of(title, value, deep, said)
        elif isinstance(value, list) and value and all(isinstance(x, list) for x in value):
            table = table_of(title, [["" if v is None else json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in x] for x in value], said=said)
            out.extend([table] if table else [])
        elif isinstance(value, list) and value:
            out.append(Table(title, ["value"], [["" if x is None else x if not isinstance(x, (dict, list)) else json.dumps(x, ensure_ascii=False)] for x in value], said=said))
        elif isinstance(value, dict):
            if any(not isinstance(v, (dict, list)) for v in value.values()):
                out.append(Table(title, ["name", "value"], [[k, "" if v is None else v] for k, v in value.items() if not isinstance(v, (dict, list))], said=said))
            for k, v in value.items():
                if isinstance(v, (dict, list)) and deep < 6 and len(out) < 60:
                    add(f"{title}#{k}", v, deep + 1)
    try:
        add(name, json.loads(text))
    except ValueError:
        got, bad = [], 0
        for x in text.splitlines():
            try:
                got += [json.loads(x)] if x.strip() else []
            except ValueError:
                bad += 1
        if bad > len(got) / 2:
            return []
        add(name, got, 0, [f"careful: {bad} lines of it are broken and were left out"] if bad else [])
    return out


def _database(name: str, path: Path) -> list[Table]:
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
    db.text_factory = lambda b: b.decode("utf-8", "replace")
    try:
        out = []
        for (table,) in db.execute("select name from sqlite_master where type in ('table', 'view') and name not like 'sqlite_%' order by name").fetchmany(60):
            try:
                got = db.execute('select * from "' + table.replace('"', '""') + '"')
                rows = [["" if v is None else v if not isinstance(v, bytes) else f"({len(v)} bytes)" for v in r] for r in got.fetchmany(MOST + 1)]
            except sqlite3.Error:                     # one broken view is no reason to lose the others
                continue
            out.append(Table(f"{name}#{table}", _names([c[0] for c in got.description]), rows[:MOST], said=[f"careful: only the first {MOST} rows were read"] if len(rows) > MOST else []))
        return out
    finally:
        db.close()


def _dates_of(z, names) -> set[int]:
    """Which cell formats of an Excel file are dates: the file itself only holds the number of days since 1900."""
    if "xl/styles.xml" not in names:
        return set()
    root, tag = ElementTree.fromstring(z.read("xl/styles.xml")), peek._tag
    own = {int(e.get("numFmtId") or 0): re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", e.get("formatCode") or "") for e in root.iter() if tag(e) == "numFmt"}
    kinds = [int(x.get("numFmtId") or 0) for e in root if tag(e) == "cellXfs" for x in e]
    return {i for i, k in enumerate(kinds) if 14 <= k <= 22 or 45 <= k <= 47 or k in own and re.search(r"[ymdhs]", own[k], re.I) and not re.search(r"[0#]", re.sub(r"s\.0+", "", own[k]))}


def _excel(name: str, path: Path) -> list[Table]:
    tag, out = peek._tag, []
    text_of = lambda e: "".join(t.text or "" for r in ([e] if tag(e) == "t" else e) for t in ([r] if tag(r) == "t" else r if tag(r) == "r" else ()) if tag(t) == "t")   # noqa: E731
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        words = [text_of(si) for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in names else []
        book = ElementTree.fromstring(z.read("xl/workbook.xml"))
        start = datetime(1904, 1, 1) if any(tag(e) == "workbookPr" and e.get("date1904") in ("1", "true") for e in book.iter()) else datetime(1899, 12, 30)
        files = {r.get("Id"): r.get("Target") or "" for r in ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels"))} if "xl/_rels/workbook.xml.rels" in names else {}
        by_number = sorted((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.search(r"\d+", n)[0]))
        sheets, dates = [], _dates_of(z, names)
        for n, s in enumerate(e for e in book.iter() if tag(e) == "sheet"):
            to = files.get(next((v for k, v in s.attrib.items() if k.endswith("}id")), ""), "")
            to = to.lstrip("/") if to.startswith("/") else f"xl/{to}"
            to = to if to in names else by_number[n] if n < len(by_number) else ""
            if to:
                sheets.append((s.get("name"), to, s.get("state") in ("hidden", "veryHidden")))

        def cell(c):
            kind, v = c.get("t") or "n", next((x.text or "" for x in c if tag(x) == "v"), "")
            if kind == "s":
                return words[int(v)] if v.isdigit() and int(v) < len(words) else v
            if kind == "inlineStr":
                return "".join(text_of(x) for x in c if tag(x) == "is")
            if kind == "b":
                return "TRUE" if v == "1" else "FALSE"
            if kind != "n" or not v:
                return v
            x = float(v)
            if (c.get("s") or "").isdigit() and int(c.get("s")) in dates and 0 <= x < 2958466:
                if x < 1:
                    s = round(x * 86400)
                    return f"{s // 3600}:{s // 60 % 60:02}" + (f":{s % 60:02}" if s % 60 else "")
                when = start + timedelta(seconds=round(x * 86400))
                return f"{when:%Y-%m-%d}" if x == int(x) else f"{when:%Y-%m-%d %H:%M:%S}"
            return int(x) if x == int(x) and abs(x) < 1e15 else x
        for title, sheet, hidden in sheets:
            rows = []
            with z.open(sheet) as f:
                for _event, r in ElementTree.iterparse(f):
                    if tag(r) != "row":
                        continue
                    cells: list = []
                    for c in (e for e in r if tag(e) == "c"):
                        at = 0
                        for ch in re.match(r"[A-Z]*", c.get("r") or "")[0]:
                            at = at * 26 + ord(ch) - 64
                        cells += [""] * (at - 1 - len(cells))
                        cells.append(cell(c))
                    rows.append(cells)
                    r.clear()
            table = table_of(f"{name}#{title}", rows, None, ["this sheet is hidden in Excel"] if hidden else [])
            if table:
                out.append(table)
    return out


def _decode(raw: bytes) -> str:
    if b"\0" in raw[:400] and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):      # UTF-16 without its mark at the start
        return raw.decode("utf-16-le" if raw[1:2] == b"\0" else "utf-16-be", "replace")
    return peek.decode(raw)[0]


_last: list = []                                      # the tables of the last files: a list with a million rows is read once, not once per question


def of_file(name: str, path: Path) -> list[Table]:
    """The tables in a file; of any text also its lines and its words. Never raises: [] = there is nothing to count."""
    try:
        st = path.stat()
        key = (name, str(path), st.st_mtime_ns, st.st_size)
        old = next((t for k, t in _last if k == key), None)
        if old is None:
            old = _of_file(name, path)
            seen: Counter = Counter()
            for t in old:                             # two with one name would both be taken, whichever is meant
                seen[t.name.lower()] += 1
                t.name += f" ({seen[t.name.lower()]})" if seen[t.name.lower()] > 1 else ""
            _last.append((key, old))
            while len(_last) > 40 or len(_last) > 1 and sum(len(t.rows) for _k, ts in _last for t in ts) > 1_500_000:
                _last.pop(0)
        return list(old)
    except Exception:
        return []


def _of_file(name: str, path: Path) -> list[Table]:
    kind = path.suffix.lower()
    if kind in (".db", ".sqlite", ".sqlite3"):
        return _database(name, path)
    if kind in (".xlsx", ".xlsm"):
        return _excel(name, path)
    text = peek._word(path).split("\n", 1)[-1] if kind == ".docx" else peek.text(path) if kind in peek.DATA else _decode(path.read_bytes())
    out: list[Table] = []
    try:
        out = _json(name, text) if kind in (".json", ".jsonl") else [] if kind in (".py", ".js", ".html", ".md") else _csv(name, text, kind in (".csv", ".tsv"))
    except (ValueError, csv.Error, RecursionError):
        pass
    if out and kind in (".csv", ".tsv", ".json", ".jsonl"):
        return out                                    # its rows are the table: its lines beside it would only count everything twice
    lines = text.splitlines()
    out.append(Table(f"{name}#lines", ["line", "text"], [[i, x] for i, x in enumerate(lines, 1)]))
    if kind in (".txt", ".md", ".docx", "") and not out[:-1]:
        out.append(Table(f"{name}#words", ["word"], [[w.lower()] for w in re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", text)]))
    return out


# ---------- lists that belong together ----------
_KEY = re.compile(r"(?:^|[\W_]|(?<=[a-z]))(?:id|nr|no|number|nummer|code|sku|key|e-?mail|isbn|ean)\.?$", re.I)


def _key(value) -> str:
    """1, 1.0 and "1 " are the same customer."""
    return norm(int(value) if isinstance(value, float) and value.is_integer() else value)


def joined(tables: list[Table]) -> list[Table]:
    """Two lists that belong together (orders with a customer_id, customers with an id) as one: so "what did the customers from Berlin buy" is one count. 12-24: it copied the figures of the wrong customer by hand."""
    out: list[Table] = []
    short = lambda t: re.sub(r"\.\w+$", "", t.name.split("#")[-1].split("/")[-1]).lower()   # noqa: E731
    tables = [t for t in tables if not t.link and t.name != FOLDER and not t.name.endswith(("#lines", "#words"))]
    for a in tables:                                  # the one that is pointed at
        low = [c.lower() for c in a.columns]
        one_ = {short(a), re.sub(r"ies$", "y", short(a)), re.sub(r"(?<=[^s])s$", "", short(a)), re.sub(r"n$", "", short(a))}
        for b in tables:
            if a is b or len(out) >= 6:
                continue
            links = [(i, k) for i, c in enumerate(b.columns) for n in one_ for k in ([low.index("id")] if "id" in low and c.lower() in (n, f"{n}_id", f"{n}id", f"{n} id", f"id_{n}") else [low.index(c.lower())] if c.lower() in low and c.lower() in (f"{n}_id", f"{n}id", f"{n}_no", f"{n}_nr", f"{n}_number") else [])]
            links += [(i, low.index(c.lower())) for i, c in enumerate(b.columns) if c.lower() in low and c.lower() != "id" and _KEY.search(c)]      # both call it the same: Kundennr, sku
            for i, k in links:
                keyed = [r for r in a.rows if _key(r[k])]
                by = {_key(r[k]): r for r in keyed}
                if len(by) < len(keyed) or not any(_key(r[i]) in by for r in b.rows[:200]):
                    continue                          # a key that stands there twice: nobody knows which one is meant
                none = [""] * len(a.columns)
                both = Table(f"{b.name} with its {short(a)}", [*b.columns, *(f"{short(a)}.{c}" for c in a.columns)], [[*r, *by.get(_key(r[i]), none)] for r in b.rows], said=[*b.said, *a.said], european=b.european or a.european)
                both.link = (a, b, short(a), k, i)
                out.append(both)
                break
    return out


def of_folder(root: Path, files: list[Path]) -> Table:
    rows, bad = [], 0
    for p in files:
        try:
            st = p.stat()
            lines: int | str = ""
            if p.suffix.lower() not in peek.DATA and st.st_size <= 5_000_000:
                raw = p.read_bytes()
                lines = "" if b"\0" in raw[:2000] and raw[:2] not in (b"\xff\xfe", b"\xfe\xff") else len(peek.decode(raw)[0].splitlines())
            rows.append([p.relative_to(root).as_posix(), p.parent.relative_to(root).as_posix(), p.suffix.lower(), st.st_size, lines, str(date.fromtimestamp(st.st_mtime))])
        except (OSError, ValueError, OverflowError):
            bad += 1
    return Table(FOLDER, ["file", "folder", "ending", "bytes", "lines", "changed"], rows, said=[f"careful: {bad} files could not be opened and are not in this"] if bad else [])


def same_rows(tables: list[Table]) -> tuple[list[Table], list[str]]:
    """The same list twice (a copy, an export that overlaps with the one before)."""
    keep, said, sets = [], [], []
    for t in tables:
        mine = Counter(tuple(str(x) for x in r) for r in t.rows) if len(t.rows) < 300_000 and not t.name.endswith(("#lines", "#words")) and len(t.columns) > 1 else Counter()
        twin = next((k for k, m in zip(keep, sets) if mine and m == mine and [c.lower() for c in k.columns] == [c.lower() for c in t.columns]), None)
        if twin:
            said.append(f"{t.name} holds exactly the same rows as {twin.name}: counted once")
            continue
        for k, m in zip(keep, sets):
            both = sum((m & mine).values()) if mine and m else 0
            if both > 2 and both >= .1 * min(len(k.rows), len(t.rows)):
                said.append(f"careful: {both} rows stand in {k.name} and in {t.name} in the same way; they were counted twice")
        keep.append(t)
        sets.append(mine)
    return keep, said


