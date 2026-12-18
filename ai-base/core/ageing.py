"""Memories that never help are put away, not deleted: they stay under "Archived and replaced" and can be put back.

The clock only counts days on which the app was used, and starts when the memory was last saved, confirmed or named in an answer. Never
touched: what the user said, wishes and rules, pinned ones, and everything that belongs to a job that still has open steps."""
from __future__ import annotations

import json
import re
from pathlib import Path

from agent_memory import db

from . import keeping, memo


def _open(base: Path) -> None:
    memo.open_db(Path(base))
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS memory_use (memory_id INTEGER PRIMARY KEY, used INTEGER DEFAULT 0, last TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS used_days (day TEXT PRIMARY KEY)")


def used(base: Path, text: str) -> list[int]:
    """The model named these in an answer ("#21"): they were of use."""
    numbers = sorted({int(n) for n in re.findall(r"(?<![\w&])#(\d{1,6})\b", str(text or ""))})
    if not numbers:
        return []
    _open(base)
    with db.conn() as c:
        marks = ",".join("?" * len(numbers))
        real = [r["id"] for r in c.execute(f"SELECT id FROM memories WHERE status='active' AND id IN ({marks})", numbers)]
        for n in real:
            c.execute("INSERT INTO memory_use (memory_id, used, last) VALUES (?,1,?) ON CONFLICT(memory_id) DO UPDATE SET used=used+1, last=excluded.last", (n, db.now()))
    return real


def _pins(base: Path) -> set[str]:
    try:
        return set(json.loads((Path(base) / "config" / "agent_state.json").read_text(encoding="utf-8")).get("pins") or [])
    except (OSError, ValueError, AttributeError):
        return set()


def stale(base: Path, days: int) -> list[dict]:
    """What would be put away now."""
    _open(base)
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT m.*, u.last AS used_last FROM memories m LEFT JOIN memory_use u ON u.memory_id=m.id WHERE m.status='active'")]
        calendar = [r["day"] for r in c.execute("SELECT day FROM used_days ORDER BY day")]
        busy = {r["goal_id"] for r in c.execute("SELECT DISTINCT goal_id FROM tasks WHERE status NOT IN ('done','cancelled')")}
        clashing = {r["clashes"] for r in rows if r["clashes"]} | {r["id"] for r in rows if r["clashes"]}
    pins, out = _pins(base), []
    for r in rows:
        if keeping.yours(r) or r["value"] in pins or r["goal_id"] in busy or r["id"] in clashing:
            continue
        since = max(str(r[k] or "")[:10] for k in ("created_at", "updated_at", "used_last"))
        if sum(1 for d in calendar if d > since) >= days:
            out.append(r)
    return out


def run(base: Path, days: int) -> int:
    """Once a day at most. Returns how many were put away."""
    _open(base)
    day = db.now()[:10]
    with db.conn() as c:
        c.execute("INSERT OR IGNORE INTO used_days (day) VALUES (?)", (day,))
    if not days or db.get_setting("aged_on") == day:
        return 0
    db.set_setting("aged_on", day)
    gone = stale(base, days)
    with db.conn() as c:
        for r in gone:
            c.execute("UPDATE memories SET status='archived', archived_at=?, retention_class='aged' WHERE id=?", (db.now(), r["id"]))
    return len(gone)
