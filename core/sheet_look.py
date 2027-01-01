"""The first lines of a table, to be seen in the page: .csv, .tsv and .xlsx (a zip with XML in it), nothing but the standard library. Only reads; formulas show the value that was saved with them, and a file written by a script often has none."""
from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROWS, COLS, CELL, BIG = 60, 20, 300, 40_000_000
OPENS = (".csv", ".tsv", ".xlsx")
_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def look(path) -> dict:
    """{rows: [[text]], more: rows that are not shown (None = not counted), sheet}"""
    path = Path(path)
    kind = path.suffix.lower()
    if kind not in OPENS:
        raise ValueError("Only tables can be shown here.")
    if not path.is_file():
        raise ValueError("The file is not there any more.")
    if path.stat().st_size > BIG:
        raise ValueError("This table is too big to be shown here.")
    rows, sheet = _xlsx(path) if kind == ".xlsx" else (_csv(path, "\t" if kind == ".tsv" else ""), "")
    shown = [[str(c)[:CELL] for c in r[:COLS]] for r in rows[:ROWS]]
    wide = max((n + 1 for r in shown for n, c in enumerate(r) if c), default=0)
    return {"rows": [(r + [""] * wide)[:wide] for r in shown], "more": max(0, len(rows) - ROWS), "sheet": sheet}


def _csv(path: Path, sign: str) -> list[list[str]]:
    data = path.read_bytes()
    text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")
    if not sign:
        first = text.split("\n", 1)[0]
        sign = max(",;\t|", key=first.count)
    return [r for r in csv.reader(io.StringIO(text), delimiter=sign) if any(r)]


def _xlsx(path: Path) -> tuple[list[list[str]], str]:
    try:
        with zipfile.ZipFile(path) as z:
            def xml(name: str):
                if z.getinfo(name).file_size > BIG * 3:
                    raise ValueError("This table is too big to be shown here.")
                data = z.read(name)
                if b"<!DOCTYPE" in data[:2000]:       # no table has one; it could blow up to gigabytes
                    raise ValueError("This file can not be read as a table.")
                return ElementTree.fromstring(data)
            names = z.namelist()
            words = ["".join(t.text or "" for t in s.iter(_M + "t")) for s in xml("xl/sharedStrings.xml").iter(_M + "si")] if "xl/sharedStrings.xml" in names else []
            title = next((s.get("name") or "" for s in xml("xl/workbook.xml").iter(_M + "sheet")), "")
            page = min((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.search(r"(\d+)\.xml", n)[1]))
            rows = []
            for row in xml(page).iter(_M + "row"):
                line: list[str] = []
                for c in row.iter(_M + "c"):
                    at = _column(c.get("r") or "", len(line))
                    if at >= COLS:
                        break
                    line += [""] * (at - len(line))
                    line.append(_value(c, words))
                if any(line):
                    rows.append(line)
            return rows, title
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, IndexError) as exc:
        raise ValueError("This file can not be read as a table.") from exc


def _column(name: str, usual: int) -> int:
    letters = re.match(r"[A-Z]+", name)
    if not letters:
        return usual
    n = 0
    for c in letters[0]:
        n = n * 26 + ord(c) - 64
    return max(n - 1, usual)


def _value(c, words: list[str]) -> str:
    if c.get("t") == "inlineStr":
        return "".join(t.text or "" for t in c.iter(_M + "t"))
    v, f = c.find(_M + "v"), c.find(_M + "f")
    if v is None or v.text is None:
        return f"={f.text}" if f is not None and f.text else ""
    return words[int(v.text)] if c.get("t") == "s" else v.text
