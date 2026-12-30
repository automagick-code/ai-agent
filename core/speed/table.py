"""The trial table: config/speed.sqlite, separate from everything else, so deleting it only forgets measurements."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_MAKE = """
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, quant TEXT, ctx TEXT, kv TEXT, mode TEXT, build TEXT, state TEXT,
  created TEXT, updated TEXT, facts TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS trials(session INTEGER, tag TEXT, config TEXT, label TEXT, state TEXT, tries INTEGER DEFAULT 1,
  started TEXT, seconds REAL, result TEXT, PRIMARY KEY(session, tag));
CREATE TABLE IF NOT EXISTS applied(quant TEXT PRIMARY KEY, at TEXT, before TEXT, session INTEGER);
"""


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def tag(config: dict, kind: str) -> str:
    """The identity of a trial: the same settings measured for the same reason are never run twice."""
    return kind + " " + json.dumps(config, sort_keys=True)


class Table:
    def __init__(self, path) -> None:
        self.path, self._lock = Path(path), threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            c = self._open()
            c.executescript(_MAKE)
            c.close()

    def _open(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=20)
        c.row_factory = sqlite3.Row
        return c

    def _do(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            c = self._open()
            try:
                cur = c.execute(sql, args)
                rows = [dict(r) for r in cur.fetchall()] if cur.description else [{"id": cur.lastrowid}]
                c.commit()
                return rows
            finally:
                c.close()

    # --- sessions ---
    def new(self, quant: str, ctx: str, kv: str, mode: str, build: str, facts: dict) -> int:
        return self._do("INSERT INTO sessions(quant,ctx,kv,mode,build,state,created,updated,facts,report) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (quant, ctx, kv, mode, build, "running", now(), now(), json.dumps(facts), "{}"))[0]["id"]

    def session(self, sid: int) -> dict | None:
        rows = self._do("SELECT * FROM sessions WHERE id=?", (sid,))
        return self._full(rows[0]) if rows else None

    @staticmethod
    def _full(row: dict) -> dict:
        return dict(row, facts=json.loads(row["facts"] or "{}"), report=json.loads(row["report"] or "{}"))

    def sessions(self, quant: str = "") -> list[dict]:
        rows = self._do("SELECT * FROM sessions WHERE quant=? OR ?='' ORDER BY id DESC LIMIT 40", (quant, quant))
        return [self._full(r) for r in rows]

    def save(self, sid: int, state: str | None = None, report: dict | None = None, facts: dict | None = None) -> None:
        for name, value in (("state", state), ("report", report), ("facts", facts)):
            if value is not None:
                self._do(f"UPDATE sessions SET {name}=?, updated=? WHERE id=?",
                         (value if isinstance(value, str) else json.dumps(value), now(), sid))

    def unfinished(self) -> int:
        """At app start: a session still marked running was cut off (app closed, PC restarted). Returns how many."""
        n = len(self._do("SELECT id FROM sessions WHERE state='running'"))
        self._do("UPDATE sessions SET state='paused' WHERE state='running'")
        return n

    def outdated(self, rules: int) -> int:
        """Tests made by older rules no longer count: they stay to be read, but nothing can be used or gone on with. Returns how many."""
        old = [s for s in self._do("SELECT id, facts FROM sessions WHERE state IN ('done', 'paused')") if json.loads(s["facts"] or "{}").get("rules") != rules]
        for s in old:
            self._do("UPDATE sessions SET state='old' WHERE id=?", (s["id"],))
        return len(old)

    # --- trials ---
    def begin(self, sid: int, key: str, config: dict, label: str) -> int:
        """Marks a trial as running BEFORE its server starts, so a trial that takes the PC down is known afterwards. Returns how often
        it was started."""
        old = self._do("SELECT tries FROM trials WHERE session=? AND tag=?", (sid, key))
        tries = old[0]["tries"] + 1 if old else 1
        self._do("INSERT OR REPLACE INTO trials(session,tag,config,label,state,tries,started,result) VALUES(?,?,?,?,?,?,?,'{}')",
                 (sid, key, json.dumps(config), label, "running", tries, now()))
        return tries

    def end(self, sid: int, key: str, state: str, result: dict, seconds: float) -> None:
        self._do("UPDATE trials SET state=?, result=?, seconds=? WHERE session=? AND tag=?",
                 (state, json.dumps(result), round(seconds, 1), sid, key))

    def drop(self, sid: int, key: str) -> None:
        self._do("DELETE FROM trials WHERE session=? AND tag=?", (sid, key))

    def trial(self, sid: int, key: str) -> dict | None:
        rows = self._do("SELECT * FROM trials WHERE session=? AND tag=?", (sid, key))
        return self._trial(rows[0]) if rows else None

    @staticmethod
    def _trial(row: dict) -> dict:
        return dict(row, config=json.loads(row["config"]), result=json.loads(row["result"] or "{}"))

    def trials(self, sid: int) -> list[dict]:
        return [self._trial(r) for r in self._do("SELECT * FROM trials WHERE session=? ORDER BY rowid", (sid,))]

    # --- what "Back to before" restores ---
    def remember(self, quant: str, before: dict, sid: int) -> None:
        """The oldest state wins: using a second result must not make the first one "before"."""
        self._do("INSERT OR IGNORE INTO applied(quant,at,before,session) VALUES(?,?,?,?)", (quant, now(), json.dumps(before), sid))
        self._do("UPDATE applied SET session=?, at=? WHERE quant=?", (sid, now(), quant))

    def before(self, quant: str) -> dict | None:
        rows = self._do("SELECT * FROM applied WHERE quant=?", (quant,))
        return dict(rows[0], before=json.loads(rows[0]["before"])) if rows else None

    def forget(self, quant: str) -> None:
        self._do("DELETE FROM applied WHERE quant=?", (quant,))
