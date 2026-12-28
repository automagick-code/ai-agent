"""Deleted files: config/trash holds the same folders as the disk, and each name gets the date and time it was deleted.
Nothing is really gone until keep.days are over, or the space runs out."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path

from . import home

_lock = threading.RLock()
_many: dict = {}                                      # base -> rows not written down yet, see many()


def _home(base: Path) -> Path:
    return home.kept(base) / "trash"


def _index(base: Path) -> Path:
    return _home(base) / "index.json"


def listing(base: Path) -> list[dict]:
    try:
        data = json.loads(_index(base).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save(base: Path, rows: list[dict]) -> None:
    file = _index(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    temp.replace(file)


def size(path: Path) -> int:
    try:
        if path.is_dir():
            return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
        return path.stat().st_size
    except OSError:
        return 0


def place(base: Path, path: Path, home: Path | None = None) -> Path:
    """Where it goes: trash/C/Users/me/project/name.2026-12-15_231045.txt"""
    home = home or _home(base)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    drive = path.drive.strip(":\\/").replace("\\", "_").replace("/", "_")
    inside = [x for x in path.parent.parts if x not in (path.anchor, path.drive)]
    folder = home.joinpath(*([drive] if drive else []), *inside)
    name = f"{path.stem}.{stamp}{path.suffix}" if path.stem else f"{path.name}.{stamp}"
    if len(str(folder / name)) > 235:                 # too long for Windows
        folder = home / "long" / hashlib.sha1(str(path.parent).encode()).hexdigest()[:12]
        name = name[-100:]
    target, n = folder / name, 1
    while target.exists():
        n += 1
        target = folder / f"{path.stem}.{stamp}-{n}{path.suffix}"
    return target


def _same_disk(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_dev == b.stat().st_dev
    except OSError:
        return False


def put(base: Path, path: Path, now_at: Path | None = None) -> Path:
    """Moves path (or the copy of it at now_at) to the trash. Returns where it is now. On the same disk this is
    instant and takes no space, whatever the size; a big file on another disk gets a .trash folder on that disk."""
    source = now_at or path
    _home(base).mkdir(parents=True, exist_ok=True)
    home = None
    if not _same_disk(source.parent, _home(base)) and size(source) > 200_000_000:
        home = (source.parent if now_at is None else path.parent) / ".trash"
    target = place(base, path, home)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(source, target)
    except OSError:
        if _same_disk(source.parent, target.parent):          # in use: leave it whole, do not take half of it away
            raise
        shutil.move(str(source), str(target))
    note(base, path, target)
    return target


def note(base: Path, path: Path, target: Path) -> None:
    row = {"from": str(path), "at": str(target), "time": time.time(), "size": size(target), "folder": target.is_dir()}
    with _lock:
        if (rows := _many.get(str(base))) is None:
            return _save(base, listing(base) + [row])
        rows.append(row)
        if len(rows) >= 2000:
            _save(base, listing(base) + rows)
            rows.clear()


@contextlib.contextmanager
def many(base: Path):
    """For a command that deleted thousands of files: the list is written once and not after each file (12-26: a folder copied into itself was deleted, and the app wrote the list for more than ten minutes)."""
    with _lock:
        _many[str(base)] = rows = []
        try:
            yield
        finally:
            del _many[str(base)]
            if rows:
                _save(base, listing(base) + rows)


def back(base: Path, at: str) -> str:
    """Puts one thing back where it was."""
    with _lock:
        rows = listing(base)
        row = next((r for r in rows if r["at"] == at), None)
        if not row or not Path(row["at"]).exists():
            raise ValueError("That is no longer in the trash.")
        path = Path(row["from"])
        if path.exists():
            raise ValueError(f"There is something at {path} again, so it was left alone. Move or rename that first.")
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(row["at"], str(path))
        _save(base, [r for r in rows if r is not row])
    return str(path)


def drop(base: Path, at: str) -> None:
    """One thing is used elsewhere (undo moved it back): only forget it."""
    with _lock:
        _save(base, [r for r in listing(base) if r["at"] != at])


def _remove(row: dict) -> None:
    path = Path(row["at"])
    try:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
        for folder in list(path.parents)[:12]:           # the empty folders above it
            if folder.name in ("trash", ".trash", "config"):
                break
            folder.rmdir()
    except OSError:
        pass


def empty(base: Path) -> int:
    """His button: everything in it is gone for good, and what was deleted can not be undone any more."""
    with _lock:
        rows = listing(base)
        for row in rows:
            _remove(row)
        left = [r for r in rows if Path(r["at"]).exists()]      # open in another program: it stays on the list
        _save(base, left)
        return len(rows) - len(left)


def tidy(base: Path, days: float, most: float, free: float) -> int:
    """Older than days go; then the oldest, until the space (most, in bytes) and the free disk (free) are fine.
    What was deleted in the last day always stays, however full the disk is."""
    with _lock:
        rows = sorted((r for r in listing(base) if Path(r["at"]).exists()), key=lambda r: r["time"])
        before = len(rows)
        limit, young, total = time.time() - days * 86400, time.time() - 86400, sum(r["size"] for r in rows)
        try:
            left = shutil.disk_usage(_home(base) if _home(base).exists() else base).free
        except OSError:
            left = free
        while rows and (rows[0]["time"] < limit or (rows[0]["time"] < young and (total > most or left < free))):
            old = rows.pop(0)
            _remove(old)
            total, left = total - old["size"], left + old["size"]
        if before != len(listing(base)) or before != len(rows):
            _save(base, rows)
        return before - len(rows)
