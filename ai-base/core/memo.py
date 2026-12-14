"""Long-term memory in agent_memory's database: add, list, remove, and recall by keyword."""
from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from agent_memory import db, memory, tasks  # noqa: E402

_PROJECT = "memory"
_COMMON = {"that", "this", "with", "then", "from", "have", "make", "file", "files", "task", "tasks", "your", "what",
           "create", "please", "users", "into", "will", "when"}


def bucket() -> int:
    """The everywhere project's id. The database must already be open."""
    with db.conn() as c:
        row = c.execute("SELECT id FROM projects WHERE name=?", (_PROJECT,)).fetchone()
    return row["id"] if row else tasks.create_project(_PROJECT)


def open_db(base: Path) -> int:
    """Point agent_memory at the app folder's database (or a .db file). Returns the memories' project id."""
    path = base if base.suffix == ".db" else base / "config" / "memory.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    db.set_path(str(path))
    db.init_schema()
    with db.conn() as c:
        c.execute("UPDATE memories SET status='expired' WHERE status='active' AND expires_at < ?", (db.now(),))
    return bucket()


def add(base: Path, kind: str, text: str, project_id=None, scope: str = "project") -> None:
    bucket = open_db(base)
    memory.memory_write(kind, text[:200], text, scope=scope, project_id=project_id or bucket)


def visible(row: dict, bucket: int, project_id=None) -> bool:
    """Saved for everywhere, or in the project at hand."""
    return row["scope"] == "global" or row["project_id"] in (bucket, project_id, None)


def items(base: Path, kind: str) -> list[dict]:
    """Active memories of one kind from every project, oldest first."""
    open_db(base)
    with db.conn() as c:
        rows = c.execute("SELECT id, value, scope, project_id FROM memories WHERE kind=? AND status='active' ORDER BY id",
                         (kind,)).fetchall()
    return [dict(r) for r in rows]


def remove(memory_id: int) -> None:
    memory.memory_archive(memory_id)


def supersede(memory_id: int) -> None:
    """Replaced by something newer: kept, but never sent again."""
    with db.conn() as c:
        c.execute("UPDATE memories SET status='superseded', updated_at=? WHERE id=?", (db.now(), memory_id))


def old(base: Path, limit: int = 100) -> list[dict]:
    """Archived and replaced entries, newest first."""
    open_db(base)
    with db.conn() as c:
        rows = c.execute("SELECT id, value, status FROM memories WHERE status!='active' "
                         "ORDER BY updated_at DESC, id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def restore(memory_id: int) -> None:
    with db.conn() as c:
        c.execute("UPDATE memories SET status='active', archived_at=NULL, updated_at=? WHERE id=?", (db.now(), memory_id))


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_]{4,}", str(text).lower())} - _COMMON


def related(texts: list[str], query: str, limit: int) -> list[str]:
    """The texts sharing the most words with the current job (at least two, or one if the job is tiny)."""
    wanted = words(query)
    need = min(2, len(wanted)) or 1
    scored = [(len(wanted & words(t)), i, t) for i, t in enumerate(texts)]
    best = sorted((s for s in scored if s[0] >= need), reverse=True)[:limit]
    return [t for _score, _i, t in best]
