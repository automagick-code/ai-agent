"""What the security bot decided (core/guard.py), with the reason: he sees it on the page Permissions. Kept in config/guard.json, the newest 200."""
from __future__ import annotations

import json
import re
import threading
import time

from . import home

KEPT = 200
_lock = threading.RLock()


def _file(base):
    return home.kept(base) / "guard.json"


def listing(base) -> list[dict]:
    """The newest first."""
    try:
        rows = json.loads(_file(base).read_text(encoding="utf-8"))
        return list(reversed(rows)) if isinstance(rows, list) else []
    except (OSError, ValueError):
        return []


def note(base, chat: str, name: str, what: str, go: bool, why: str, quote: str, by: str) -> None:
    with _lock:
        rows = [*reversed(listing(base)), {"time": time.time(), "chat": chat, "name": name, "what": re.sub(r"\s+", " ", str(what))[:300], "go": go, "why": why, "quote": quote, "by": by}][-KEPT:]
        file = _file(base)
        file.parent.mkdir(parents=True, exist_ok=True)
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        temp.replace(file)
