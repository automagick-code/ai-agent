"""How each file was when the job began, so the facts under the answer compare files, not lists of edits (12-21 stand-in: a fix was
made and taken back, and the app said "Files changed: shelf/persist.py"). The text is kept just before the first change of a file."""
from __future__ import annotations

import hashlib
from pathlib import Path

from agent_memory import db

MOST = 1_000_000                    # bytes; of a bigger file only its fingerprint is kept
_CREATE = ("CREATE TABLE IF NOT EXISTS wp_before (goal_id INTEGER, path TEXT, there INTEGER, print TEXT, text BLOB, after TEXT DEFAULT '', "
           "PRIMARY KEY (goal_id, path))")


def _key(path) -> str:
    try:
        return str(Path(path).resolve())
    except OSError:
        return str(path)


def _read(path: str) -> tuple[int, str, bytes | None]:
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return 0, "", None
    return 1, hashlib.sha256(raw).hexdigest(), raw if len(raw) <= MOST else None


def note(goal_id, path) -> None:
    """Call it before every change; only the first one per file counts."""
    key = _key(path)
    if goal_id is None or Path(key).is_dir():
        return
    with db.conn() as c:
        c.execute(_CREATE)
        if c.execute("SELECT 1 FROM wp_before WHERE goal_id=? AND path=?", (goal_id, key)).fetchone():
            return
    there, mark, text = _read(key)
    with db.conn() as c:
        c.execute("INSERT OR IGNORE INTO wp_before (goal_id, path, there, print, text) VALUES (?,?,?,?,?)", (goal_id, key, there, mark, text))


def rows(goal_id) -> list[dict]:
    with db.conn() as c:
        c.execute(_CREATE)
        return [dict(r) for r in c.execute("SELECT * FROM wp_before WHERE goal_id=? ORDER BY rowid", (goal_id,))]


def state(goal_id) -> dict[str, str]:
    """{path: "new" | "changed" | "deleted" | "same"} for every file the job touched, as it is NOW against the start of the job."""
    out = {}
    for r in rows(goal_id):
        there, mark, _ = _read(r["path"])
        out[r["path"]] = ("new" if there else "same") if not r["there"] else "deleted" if not there else "changed" if mark != r["print"] else "same"
    return out


def text(goal_id, path) -> str | None:
    """The file's text at the start of the job (None: it was not there, or was never touched)."""
    key = _key(path)
    return next((bytes(r["text"] or b"").decode("utf-8", "replace") for r in rows(goal_id) if r["path"] == key and r["there"]), None)


def ended(goal_id) -> None:
    """How the files are when the job stops: whoever changes them later is not overruled by put_back."""
    with db.conn() as c:
        c.execute(_CREATE)
        for r in c.execute("SELECT path FROM wp_before WHERE goal_id=?", (goal_id,)).fetchall():
            c.execute("UPDATE wp_before SET after=? WHERE goal_id=? AND path=?", (_read(r["path"])[1] or "gone", goal_id, r["path"]))


def put_back(goal_id, recycle) -> tuple[list[str], list[str]]:
    """The files of a job as they were before it: (done, left alone and why). recycle(path) takes away a file the job made."""
    done, left = [], []
    for r in rows(goal_id):
        path, (there, mark, _) = Path(r["path"]), _read(r["path"])
        if (there, mark) == (r["there"], r["print"] or ""):
            continue
        if r["after"] and r["after"] != (mark or "gone"):
            left.append(f"{path}: changed again since then, left as it is")
        elif not r["there"]:
            recycle(path)
            done.append(f"{path}: taken away again (it was new; it is in the recycle bin)")
        elif r["text"] is None:
            left.append(f"{path}: too big, no copy was kept")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bytes(r["text"]))
            done.append(f"{path}: as it was before")
    return done, left
