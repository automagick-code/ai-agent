"""Save and load chats from a JSON file on disk."""
from __future__ import annotations

import json
from pathlib import Path

from . import home

_MAX_CHATS = 60                                       # the page keeps 30 and gives the rest to old_chats.py first
_NAME = "chats.json"


def load(base: Path) -> list:
    """Return a list of chat dicts.  [] on missing or broken file."""
    p = home.kept(base) / _NAME
    try:
        raw = p.read_text(encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, list):
            # Keep at most _MAX_CHATS entries
            return data[:_MAX_CHATS]
    except Exception:
        pass
    return []


def save(base: Path, chats: list) -> None:
    """Write *chats* (truncated to _MAX_CHATS) to disk."""
    p = home.kept(base) / _NAME
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(chats[:_MAX_CHATS], ensure_ascii=False, indent=2), encoding="utf-8")
