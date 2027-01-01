"""Important files: a label, not a lock. Found by themselves (databases, git, the program files of a project) or named by
the project sheet. Deleting or emptying one means: think twice."""
from __future__ import annotations

import os
import time
from pathlib import Path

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


def table(base: Path, opt, roots, sheet=None) -> dict[Path, str]:
    """path -> why it is important."""
    if opt("important.on") is False:
        return {}
    key = "|".join(map(str, roots))
    at, out = _seen.get(key, (0.0, {}))
    if time.monotonic() - at < FRESH and at:
        return out
    out = {}
    for root in roots:
        try:
            if opt("important.code"):
                out |= {p: "a program file of the project" for p in _most_used(base, root, int(opt("important.code")))}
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
    except Exception:
        pass
    _seen[key] = (time.monotonic(), out)
    return out


def forget() -> None:
    """Something changed: look again next time."""
    _seen.clear()
