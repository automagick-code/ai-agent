"""Important files: a label, not a lock. Found by themselves (databases, git, most used code), named by the project sheet,
or saved as a memory of type "important". Deleting or emptying one means: think twice."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from agent_memory import db

from . import memo

KIND = "important_file"
_DB = {".db", ".sqlite", ".sqlite3", ".db3", ".mdb", ".accdb"}
_seen: dict[str, tuple[float, dict]] = {}
FRESH = 60          # seconds a list is good for


def _databases(root: Path, deep: int = 4) -> list[Path]:
    out, started = [], time.monotonic()
    for folder, inner, names in os.walk(root):
        level = len(Path(folder).relative_to(root).parts)
        inner[:] = [d for d in inner if level < deep and d not in ("node_modules", "__pycache__", ".git", "venv", ".venv", "Models")]
        out += [Path(folder) / n for n in names if Path(n).suffix.lower() in _DB]
        if time.monotonic() - started > 2 or len(out) > 200:
            break
    return out


def _most_used(base: Path, root: Path, count: int) -> list[Path]:
    """From the code map, only if it was already made: making it here would be slow."""
    if not count:
        return []
    from .code import codemap, index
    if not index._store(base, root).is_file() and str(root) not in index._open:
        return []
    score = codemap.rank(index.load(base, root))
    names = sorted((n for n in score if "test" not in n.lower()), key=lambda n: -score[n])
    return [root / n for n in names[:count]]


def _path_in(text: str, root: Path | None) -> tuple[Path, str] | None:
    """"path: what it is for" -> both."""
    found = re.match(r"\s*[\"'`]?((?:[A-Za-z]:)?[^:\"'`*?<>|]+?)[\"'`]?\s*(?::|\s-\s|\s=\s|$)\s*(.*)", str(text), re.S)
    if not found or not re.search(r"[./\\]", found[1]):
        return None
    path = Path(found[1].strip().replace("\\", "/")).expanduser()
    if not path.is_absolute() and not re.match(r"[A-Za-z]:/", str(path).replace("\\", "/")):
        if root is None:
            return None
        path = root / path
    return path, " ".join(found[2].split())[:200]


def from_memories(base: Path, root: Path | None) -> dict[Path, str]:
    memo.open_db(base)
    with db.conn() as c:
        rows = c.execute("SELECT id, value FROM memories WHERE kind=? AND status='active'", (KIND,)).fetchall()
    out = {}
    for r in rows:
        found = _path_in(r["value"], root)
        if found:
            out[found[0]] = f"{found[1] or 'marked important'} (memory #{r['id']})"
    return out


def table(base: Path, opt, roots, sheet=None) -> dict[Path, str]:
    """path -> why it is important."""
    key = "|".join(map(str, roots))
    at, out = _seen.get(key, (0.0, {}))
    if time.monotonic() - at < FRESH and at:
        return out
    out = {}
    for root in roots:
        try:
            if opt("important.code"):
                out |= {p: "one of the most used code files" for p in _most_used(base, root, int(opt("important.code")))}
            if opt("important.db"):
                out |= {p: "a database: it holds saved data" for p in _databases(root)}
            if opt("important.git") and (root / ".git").exists():
                out[root / ".git"] = "the project's whole history"
        except Exception:                     # a list that cannot be made must not stop the work
            pass
    try:
        if opt("important.sheet"):
            from . import sheet as sheets
            out |= sheets.important(base)
        if opt("important.memory"):
            out |= from_memories(base, roots[0] if roots else None)
    except Exception:
        pass
    _seen[key] = (time.monotonic(), out)
    return out


def forget() -> None:
    """Something changed: look again next time."""
    _seen.clear()
