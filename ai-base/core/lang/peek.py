"""What is in a file, as text, also when it is no text file: a database (tables, columns, first rows), an Excel or Word file, a zip. Only for looking: the file is never changed.
12-23: "how many customers from berlin are in shop.db": nobody was told that there is a shop.db, let alone what is in it."""
from __future__ import annotations

import re
import sqlite3
import zipfile
from pathlib import Path
from xml.etree import ElementTree

DATA = {".db", ".sqlite", ".sqlite3", ".xlsx", ".xlsm", ".docx", ".zip"}
ROWS, MOST = 4, 12000


def decode(raw: bytes) -> tuple[str, str]:
    """(text, how it is written when that is unusual)."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace"), "UTF-16"
    if raw[:3] == b"\xef\xbb\xbf":
        return raw.decode("utf-8-sig", "replace"), "UTF-8 with a mark at the start (utf-8-sig)"
    try:
        return raw.decode("utf-8"), ""
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace"), "Windows-1252"


def habits(name: str, text: str) -> str:
    """What a program that reads it must know: ", fields separated by ; , decimal comma". (12-23: three programs in a row read such a list with the comma, 30 s each time.)"""
    if not str(name).lower().endswith((".csv", ".tsv", ".txt")):
        return ""
    lines = [x for x in text.splitlines()[:12] if x.strip()][:8]
    sign = next((c for c in (";", "\t", "|") if len(lines) > 1 and len({x.count(c) for x in lines}) == 1 and lines[0].count(c)), "")
    if not sign:
        return ""
    comma = any(re.fullmatch(r"-?[\d.]*\d,\d{1,2}", cell.strip().strip('"')) for x in lines[1:] for cell in x.split(sign))
    return f", fields separated by {'a tab' if sign == chr(9) else sign}" + (", decimal comma" if comma else "")


def _database(path: Path) -> str:
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
    out = []
    try:
        for name, kind in db.execute("select name, type from sqlite_master where type in ('table', 'view') and name not like 'sqlite_%' order by name").fetchmany(40):
            quoted = '"' + name.replace('"', '""') + '"'
            columns = [f"{c[1]} {c[2]}".strip() for c in db.execute(f"pragma table_info({quoted})")]
            count = db.execute(f"select count(*) from {quoted}").fetchone()[0]
            out.append(f"{kind} {name} ({count} rows): {', '.join(columns)}")
            out += ["  " + " | ".join(str(v)[:60] for v in row) for row in db.execute(f"select * from {quoted} limit {ROWS}")]
    finally:
        db.close()
    return "SQLite database (Python: sqlite3)\n" + "\n".join(out)


def _tag(e) -> str:
    return e.tag.rsplit("}", 1)[-1]


def _excel(path: Path, most: int = 25) -> str:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        words = ["".join(t.text or "" for t in si.iter() if _tag(t) == "t") for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in names else []
        titles = [s.get("name") for s in ElementTree.fromstring(z.read("xl/workbook.xml")).iter() if _tag(s) == "sheet"]
        out = ["Excel file (no package for it is here by itself: read it with zipfile + xml, or get openpyxl)"]
        sheets = sorted((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.search(r"\d+", n)[0]))
        for title, name in list(zip(titles, sheets))[:6]:
            rows = [r for r in ElementTree.fromstring(z.read(name)).iter() if _tag(r) == "row"]
            out.append(f"sheet {title} ({len(rows)} rows):")
            for r in rows[:most]:
                cells = []
                for c in r:
                    v = next((x.text or "" for x in c.iter() if _tag(x) in ("v", "t")), "")
                    cells.append(words[int(v)] if c.get("t") == "s" and v.isdigit() and int(v) < len(words) else v)
                out.append("  " + " | ".join(x[:60] for x in cells))
    return "\n".join(out)


def _word(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        body = ElementTree.fromstring(z.read("word/document.xml"))
    return "Word file, its text:\n" + "\n".join("".join(t.text or "" for t in p.iter() if _tag(t) == "t") for p in body.iter() if _tag(p) == "p")


def _zip(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        rows = [f"  {i.filename} ({i.file_size} bytes)" for i in z.infolist()]
    return f"zip with {len(rows)} entries:\n" + "\n".join(rows[:60])


def text(path) -> str:
    """The text of a text file, or what a data file holds. "" when there is nothing to see. Never raises."""
    path = Path(path)
    kind = path.suffix.lower()
    try:
        if kind in DATA:
            look = _database if kind in (".db", ".sqlite", ".sqlite3") else _excel if kind in (".xlsx", ".xlsm") else _word if kind == ".docx" else _zip
            return look(path)[:MOST]
        raw = path.read_bytes()
        if b"\0" in raw[:2000] and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            return ""
        said, how = decode(raw)
        return (f"[this file is written in {how}]\n" if how and "Windows" in how or how == "UTF-16" else "") + said
    except Exception:                                 # a broken file is no reason to stop: its name still stands in the list
        return ""


def data_files(root, most: int = 40) -> list[Path]:
    """The data files of a folder that peek can look into."""
    from .tools import SKIP
    root = Path(root)
    return [p for p in sorted(root.rglob("*")) if p.suffix.lower() in DATA and p.is_file() and not any(x in SKIP or x.startswith(".") for x in p.relative_to(root).parts[:-1])][:most]
