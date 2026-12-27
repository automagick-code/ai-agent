"""The app's SQLite database: one connection at a time, and the table every part needs (projects). Standard library only.
Other parts make their own tables. Older databases hold more tables (memories, goals, tasks...): they stay as they are, nothing reads or changes them."""
import datetime
import os
import sqlite3
from contextlib import contextmanager

_DB_PATH = ""


def set_path(path: str) -> None:
    """The database file to use from here on (see core/appdb.py)."""
    global _DB_PATH
    _DB_PATH = path


@contextmanager
def conn():
    """An open connection: saved when all went well, taken back on an error, always closed."""
    if not _DB_PATH:
        raise RuntimeError("no database chosen yet: core.appdb.open_db first")
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    c = sqlite3.connect(_DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def now() -> str:
    """The time now (UTC) as text ending in Z."""
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_schema() -> None:
    """Makes what is missing. Safe to call as often as you like."""
    with conn() as db:
        db.execute("CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, name TEXT, root_path TEXT, created_at TEXT, updated_at TEXT)")
