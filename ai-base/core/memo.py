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
_KINDS = ("note", "fact", "tool", "lesson", "preference", "rule")
_KEEP = ("task", "parent", "goal", "project", "always")
_COMMON = {"that", "this", "with", "then", "from", "have", "make", "file", "files", "task", "tasks", "your", "what",
           "create", "please", "users", "into", "will", "when"}
_KEEP_COLS = {"task": "task_id", "parent": "task_id", "goal": "goal_id", "project": "project_id", "always": None}


def open_db(base: Path) -> int:
    """Point agent_memory at the app folder's database (or a .db file). Returns the memories' project id."""
    path = base if base.suffix == ".db" else base / "config" / "memory.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    db.set_path(str(path))
    db.init_schema()
    with db.conn() as c:
        row = c.execute("SELECT id FROM projects WHERE name=?", (_PROJECT,)).fetchone()
    return row["id"] if row else tasks.create_project(_PROJECT)


def add(base: Path, kind: str, text: str, keywords: str = "", tool: str = "") -> str:
    """File one item. Returns its id so the model can update or drop it later."""
    project = open_db(base)
    res = memory.memory_write(kind, text[:120], text, scope="project", project_id=project,
                              keywords=" ".join(words(text))[:120], tool=tool)
    return str(res["id"])


def items(base: Path, kind: str) -> list[dict]:
    """Active memories of one kind, oldest first."""
    project = open_db(base)
    with db.conn() as c:
        rows = c.execute("SELECT id, value FROM memories WHERE kind=? AND project_id=? AND status='active' ORDER BY id",
                         (kind, project)).fetchall()
    return [dict(r) for r in rows]


def remove(memory_id: int) -> None:
    memory.memory_archive(memory_id)


def supersede(memory_id: int) -> None:
    """Replaced by something newer: kept, but never sent again."""
    with db.conn() as c:
        c.execute("UPDATE memories SET status='superseded', updated_at=? WHERE id=?", (db.now(), memory_id))


def old(base: Path, limit: int = 100) -> list[dict]:
    """Archived and replaced entries, newest first."""
    project = open_db(base)
    with db.conn() as c:
        rows = c.execute("SELECT id, value, status FROM memories WHERE project_id=? AND status!='active' "
                         "ORDER BY updated_at DESC, id DESC LIMIT ?", (project, limit)).fetchall()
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


def tool_items(base: Path) -> list[dict]:
    """Active data items the model can add, update #id, drop #id, or set keep on."""
    project = open_db(base)
    with db.conn() as c:
        rows = c.execute(
            "SELECT id, kind, value, keywords, tool, keep FROM memories "
            "WHERE project_id=? AND status='active' ORDER BY id", (project,)
        ).fetchall()
    out = []
    for r in rows:
        out.append({"id": r["id"], "kind": r["kind"], "value": r["value"],
                    "keywords": r["keywords"], "tool": r["tool"], "keep": r["keep"] or ""})
    return out


def tool(base: Path, args: dict) -> str:
    """The `memory` tool: add a data item, update #id, drop #id, or set its keep level."""
    text = " ".join(str(args.get("text", "")).split())[:300]
    kind = str(args.get("kind", "")).lower().strip()
    if not kind or kind not in _KINDS:
        raise ValueError(f"kind must be one of: {', '.join(_KINDS)}")
    keep = str(args.get("keep", "")).lower().strip()
    if keep and keep not in _KEEP:
        raise ValueError(f"keep must be one of: {', '.join(_KEEP)}")

    if args.get("id"):
        mid = int(args["id"])
        if keep:
            with db.conn() as c:
                c.execute("UPDATE memories SET keep=?, updated_at=? WHERE id=?", (keep, db.now(), mid))
            return f"Item {mid} now keeps {keep}."
        if text:
            project = open_db(base)
            memory.memory_write(kind, text[:120], text, scope="project", project_id=project,
                                keywords=" ".join(words(text))[:120], tool="")
            new_id = memory.memory_search(text, project_id=project, limit=1)[0]["id"]
            supersede(mid)
            return f"Item {mid} replaced by {new_id}."
        raise ValueError("Provide either text or keep to update #id.")

    if not text:
        raise ValueError("Nothing to remember.")
    tool_name = str(args.get("tool", "")).lower().strip() or ""
    new_id = add(base, kind, text, tool=tool_name)
    return f"Saved item #{new_id}."
