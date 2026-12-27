"""THE TOOLS THE AGENT MADE, in a backup of the settings alone. Their scripts are files in config/tools, but their cards (what a tool is for, its inputs, what was learned about it) stand in the database of the chats.
So the settings carry a small database with the cards that count everywhere. Put back alone, they are laid into the database that is there: the same name is replaced, the rest stays."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from . import appdb

NAME = "cards.db"
TABLES = ("tool_cards", "tool_card_versions")


def _has(c) -> bool:
    return c.execute("SELECT count(*) FROM sqlite_master WHERE name IN (?,?)", TABLES).fetchone()[0] == 2


def write(base, to) -> bool:
    """False = there are none."""
    source = appdb.file(Path(base))
    if not source.is_file():
        return False
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=20)) as a:
        if not _has(a):
            return False
        with closing(sqlite3.connect(to)) as b, b:
            for name in TABLES:
                b.execute(a.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()[0])
            _rows(a, b, "tool_cards", "SELECT * FROM tool_cards WHERE project_id IS NULL AND status != 'gone'")
            _rows(a, b, "tool_card_versions", "SELECT * FROM tool_card_versions WHERE card_id IN (SELECT id FROM tool_cards WHERE project_id IS NULL AND status != 'gone')")
    return True


def _rows(a, b, table: str, sql: str) -> None:
    cur = a.execute(sql)
    b.executemany(f"INSERT INTO {table} ({','.join(d[0] for d in cur.description)}) VALUES ({','.join('?' * len(cur.description))})", cur.fetchall())


def merge(target, source, tools: Path) -> None:
    """The cards of source go into target. tools: where the scripts will stand; a script without its file is no tool any more."""
    with closing(sqlite3.connect(target)) as c, closing(sqlite3.connect(source)) as s:
        s.row_factory = sqlite3.Row
        with c:
            if _has(s) and _has(c):
                for card in s.execute("SELECT * FROM tool_cards WHERE project_id IS NULL AND status != 'gone'").fetchall():
                    old = [r[0] for r in c.execute("SELECT id FROM tool_cards WHERE name=? AND project_id IS NULL", (card["name"],))]
                    for id_ in old:
                        c.execute("DELETE FROM tool_card_versions WHERE card_id=?", (id_,))
                        c.execute("DELETE FROM tool_cards WHERE id=?", (id_,))
                    new = _add(c, "tool_cards", card)
                    for v in s.execute("SELECT * FROM tool_card_versions WHERE card_id=? ORDER BY id", (card["id"],)).fetchall():
                        _add(c, "tool_card_versions", v, card_id=new)
            if _has(c):
                for id_, card in c.execute("SELECT id, card FROM tool_cards WHERE kind='script' AND status != 'gone'").fetchall():
                    name = json.loads(card).get("file")
                    if name and not (Path(tools) / name).is_file():
                        c.execute("UPDATE tool_cards SET status='gone' WHERE id=?", (id_,))


def _add(c, table: str, row, **other) -> int:
    have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
    data = {k: row[k] for k in row.keys() if k != "id" and k in have} | other
    return c.execute(f"INSERT INTO {table} ({','.join(data)}) VALUES ({','.join('?' * len(data))})", tuple(data.values())).lastrowid
