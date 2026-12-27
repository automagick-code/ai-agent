"""WHAT IS KNOWN ALREADY, so that nothing is done twice: one SQLite file beside his chats (videos.db).
files: every file that was looked at, with size, date and fingerprints. videos: what is known about a video, under the fingerprint of its content, so a copy or a moved file is known at once."""
from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import time
from pathlib import Path

from core import home

_lock = threading.RLock()
PARTS = ("facts", "words", "pictures", "about", "prints")


def file(base) -> Path:
    return home.kept(base) / "videos.db"


@contextlib.contextmanager
def door(base):
    with _lock:
        file(base).parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(file(base), timeout=30)
        try:
            c.execute("create table if not exists files(path text primary key, size integer, mtime integer, part text, full text)")
            c.execute("create table if not exists videos(id text primary key, name text, at real, facts text, words text, pictures text, about text, prints text, title text)")
            c.execute("create index if not exists by_part on files(size, part)")
            c.row_factory = sqlite3.Row
            with c:
                yield c
        finally:
            c.close()


def known(c, path: str, size: int, mtime: int) -> dict:
    """The fingerprints from last time, when the file is still the same."""
    row = c.execute("select * from files where path=? and size=? and mtime=?", (path, size, mtime)).fetchone()
    return dict(row) if row else {}


def note(c, path: str, size: int, mtime: int, part: str = "", full: str = "") -> None:
    c.execute("insert or replace into files values(?,?,?,?,?)", (path, size, mtime, part, full))


def video(base, id_: str) -> dict:
    """{facts, words, pictures, about, prints}: what is there; the rest is missing."""
    with door(base) as c:
        row = c.execute("select * from videos where id=?", (id_,)).fetchone()
    return {"id": id_, "name": row["name"], "title": row["title"] or "", **{p: json.loads(row[p]) for p in PARTS if row[p]}} if row else {"id": id_}


def put(base, id_: str, name: str, **parts) -> None:
    """Each part is written as soon as it is done. None = forget it."""
    with door(base) as c:
        c.execute("insert or ignore into videos(id, name, at) values(?,?,?)", (id_, name, time.time()))
        for part, value in parts.items():
            if part not in PARTS:
                raise KeyError(part)
            c.execute(f"update videos set {part}=?, at=? where id=?", (None if value is None else json.dumps(value, ensure_ascii=False), time.time(), id_))
        if "about" in parts:
            c.execute("update videos set title=? where id=?", ((parts["about"] or {}).get("title", ""), id_))


def places(base, id_: str) -> list[str]:
    size, part = id_.split("-", 1)
    with door(base) as c:
        rows = c.execute("select path from files where size=? and part like ?", (int(size, 16), part + "%")).fetchall()
    return sorted((r["path"] for r in rows if Path(r["path"]).is_file()), key=lambda p: (len(Path(p).parts), len(p), p))


def moved(base, old: str, new: str) -> None:
    """The old place stays in the list too: undo may bring the file back there."""
    with door(base) as c:
        c.execute("insert or replace into files select ?, size, mtime, part, full from files where path=?", (new, old))


def listing(base, find: str = "", under: str = "", most: int = 0) -> list[dict]:
    """Everything looked at so far, one line per video. find: all these words, in the name, title, summary, topics, or in what is said."""
    words, out = find.lower().split(), []
    with door(base) as c:
        rows = c.execute("select id, name, title, at, facts, about, (words is not null) heard, (pictures is not null) seen, lower(coalesce(name,'')||' '||coalesce(title,'')||' '||coalesce(about,'')) most, "
                         + ("lower(coalesce(words,''))" if words else "''") + " said from videos order by at desc").fetchall()
        where = {}
        for r in c.execute("select f.path, v.id from files f join videos v on v.id = printf('%x', f.size)||'-'||substr(f.part,1,16) where f.part != ''"):
            where.setdefault(r["id"], []).append(r["path"])
    root = str(Path(under)) if under else ""
    for r in rows:
        if not all(w in r["most"] or w in r["said"] for w in words):
            continue
        paths = [p for p in where.get(r["id"], []) if not root or p == root or Path(root) in Path(p).parents]
        if root and not paths:
            continue
        paths = sorted((p for p in paths if Path(p).is_file()), key=lambda p: (len(Path(p).parts), len(p), p))
        about, facts = json.loads(r["about"] or "{}"), json.loads(r["facts"] or "{}")
        out.append({"id": r["id"], "name": r["name"], "path": paths[0] if paths else "", "copies": max(0, len(paths) - 1), "title": r["title"] or "", "summary": about.get("summary", ""), "kind": about.get("kind", ""),
                    "tags": about.get("tags", []), "topics": about.get("topics", []), "length": facts.get("length", 0), "size": facts.get("size", 0), "date": facts.get("date", ""), "width": facts.get("width", 0), "height": facts.get("height", 0),
                    "sound": facts.get("sound", ""), "heard": bool(r["heard"]), "seen": bool(r["seen"])})
        if most and len(out) >= most:
            break
    return out
