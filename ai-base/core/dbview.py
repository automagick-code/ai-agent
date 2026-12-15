"""Looks inside a SQLite database. It can only read: the file is opened read-only and only SELECT is let through."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

ROWS, CELL, LIMIT, SECONDS = 100, 600, 24_000, 15
_READ = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, getattr(sqlite3, "SQLITE_RECURSIVE", 33)}
_PRAGMAS = {"table_info", "table_xinfo", "index_list", "index_info", "foreign_key_list", "table_list"}


def _only_reading(action, first, second, *_):
    if action in _READ and not (action == sqlite3.SQLITE_FUNCTION and second == "load_extension"):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and str(first).lower() in _PRAGMAS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _tables(c) -> str:
    out = []
    for name, kind in c.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') "
                                "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
        try:
            columns = ", ".join(f"{r[1]} {r[2]}".strip() for r in c.execute(f"PRAGMA table_info({_quote(name)})"))
            count = c.execute(f"SELECT count(*) FROM {_quote(name)}").fetchone()[0]
            out.append(f"{name} ({count} rows{', view' if kind == 'view' else ''}): {columns}")
        except sqlite3.Error as exc:
            out.append(f"{name}: could not be read ({exc})")
    return "\n".join(out) or "(no tables)"


def _cell(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    text = str(value).replace("\r", "").replace("\n", "\\n")
    return text if len(text) <= CELL else text[:CELL] + f"...[{len(text)} characters]"


def look(path: Path, sql: str = "") -> str:
    """Without sql: the tables and their columns. With it: every value beside the real name of its column."""
    with path.open("rb") as f:
        if f.read(16) != b"SQLite format 3\0":
            raise ValueError(f"{path.name} is not a SQLite database.")
    try:
        c = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        raise ValueError(f"Could not open the database: {exc}") from exc
    end = time.monotonic() + SECONDS
    try:
        c.text_factory = lambda b: b.decode("utf-8", "replace")
        c.set_authorizer(_only_reading)
        c.set_progress_handler(lambda: time.monotonic() > end, 10_000)
        if not str(sql or "").strip():
            return _tables(c)
        try:
            cursor = c.execute(str(sql))
            names = [d[0] for d in cursor.description or []]
            rows = cursor.fetchmany(ROWS + 1)
        except (sqlite3.Error, sqlite3.Warning) as exc:
            said = str(exc)
            if "not authorized" in said or "readonly" in said or "prohibited" in said:
                raise ValueError("This tool only reads: use one SELECT. To change saved memories use the memory tool.") from exc
            if "interrupted" in said:
                raise ValueError(f"Stopped after {SECONDS} seconds. Ask for less.") from exc
            raise ValueError(f"{said}\nThe tables are:\n{_tables(c)[:6000]}") from exc
        if not rows:
            return "0 rows. Columns: " + ", ".join(names)
        out, size = [], 0
        for n, row in enumerate(rows[:ROWS], 1):
            line = f"{n}. " + " | ".join(f"{k}={_cell(v)}" for k, v in zip(names, row))
            if out and size + len(line) > LIMIT:
                break
            out.append(line[:LIMIT])
            size += len(line)
        more = len(out) < len(rows)
        return "\n".join(out) + (f"\n[Only the first {len(out)} rows. There are more: use WHERE, LIMIT and OFFSET, or count(*).]"
                                 if more else f"\n[{len(out)} row{'s' * (len(out) != 1)}, all shown]")
    finally:
        c.close()
