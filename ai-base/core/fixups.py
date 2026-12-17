"""Repairs to saved memories that were prepared outside the app (config/memory_fixes.json). Done once at the start, by the app itself,
so nothing else writes to its database. Every old text stays under "Archived and replaced" and can be put back."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from agent_memory import memory

from . import items, memo


def run(base: Path) -> int:
    file = base / "config" / "memory_fixes.json"
    if not file.is_file():
        return 0
    count = 0
    try:
        memo.open_db(base)
        for fix in json.loads(file.read_text(encoding="utf-8")):
            row = memory.memory_get(int(fix["id"]))
            if not row or (fix.get("starts") and not row["value"].startswith(fix["starts"])):       # changed meanwhile: leave it
                continue
            if fix.get("restore") and row["status"] == "archived":
                memo.restore(row["id"])
            elif fix.get("drop") and row["status"] == "active":
                memory.memory_archive(row["id"])
            elif fix.get("text") and row["status"] == "active":
                items.apply(base, {"op": "update", "id": row["id"], "text": fix["text"], **({"keep": fix["keep"]} if fix.get("keep") else {})})
            else:
                continue
            count += 1
        file.replace(file.with_suffix(".done"))
    except Exception:
        logging.exception("memory fixes")
    return count
