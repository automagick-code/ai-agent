"""The app's own database, config/memory.db: projects, project sheets, tool cards. (Its name is older than what is in it.)"""
from __future__ import annotations

from pathlib import Path

from . import db, home


def file(base: Path) -> Path:
    return home.kept(base) / "memory.db"


def open_db(base: Path) -> None:
    """Everything that uses core/db.py works on this app's database from here on."""
    path = file(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    db.set_path(str(path))
    db.init_schema()
