"""Finding saved memories: full-text search (SQLite FTS5) and, when there is a small model for it, by meaning (see meaning.py);
then ranked and cut to a size limit.

The index is built in memory for each search from the rows that may be seen, so it is never out of date."""
from __future__ import annotations

import datetime
import re
import sqlite3

from agent_memory import db

from . import alike, meaning, memo

_SKIP = {"the", "and", "for", "that", "this", "with", "then", "from", "have", "make", "your", "what", "create",
         "please", "into", "will", "when", "you", "can", "are", "was", "how", "now", "all", "not", "but", "use",
         "file", "files", "task", "tasks", "user", "users", "its", "about", "does", "did", "one", "two"}
_WHERE = {"task": 0.6, "goal": 0.4, "project": 0.2}


def terms(text: str) -> list[str]:
    return list(dict.fromkeys(w for w in re.findall(r"[a-z0-9_]{3,}", str(text).lower()) if w not in _SKIP))[:40]


def _seen(row: dict, bucket: int, project_id, goal_id, task_ids, wide: bool) -> bool:
    """May this item be found from here? wide also opens older jobs of the same project."""
    scope, mine = row["scope"], memo.visible(row, bucket, project_id)
    if scope in ("global", "project"):
        return mine
    if scope == "goal":
        return row["goal_id"] == goal_id or (wide and mine)
    return row["task_id"] in task_ids or (wide and mine)


def _relevance(rows: list[dict], words: list[str]) -> dict:
    """item number -> 0..1, for the items that match at least one word."""
    try:
        index = sqlite3.connect(":memory:")
        index.execute("CREATE VIRTUAL TABLE t USING fts5(value, tags, tokenize='porter unicode61')")
        index.executemany("INSERT INTO t(rowid, value, tags) VALUES (?, ?, ?)",
                          [(r["id"], r["value"], r["keywords"] or "") for r in rows])
        found = index.execute("SELECT rowid, -bm25(t, 1.0, 2.0) FROM t WHERE t MATCH ?",
                              (" OR ".join(f'"{w}"' for w in words),)).fetchall()
        index.close()
    except sqlite3.OperationalError:          # a Python built without FTS5
        wanted = set(words)
        found = [(r["id"], len(wanted & set(terms(f"{r['value']} {r['keywords'] or ''}")))) for r in rows]
        found = [f for f in found if f[1]]
    top = max((score for _i, score in found), default=0) or 1
    return {number: max(score / top, 0.05) for number, score in found}


def _fresh(stamp: str) -> float:
    try:
        then = datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)
    except (TypeError, ValueError):
        return 0.0
    return 1 / (1 + max((datetime.datetime.now(datetime.UTC) - then).days, 0) / 30)


def search(bucket: int, query: str, project_id=None, goal_id=None, task_ids=(), wide: bool = False,
           skip: str = "", limit: int = 10, chars: int = 4000, prefer=(), others: bool = False) -> list[dict]:
    """The best matches, best first. Two that say the same never come together. others: only what belongs to other
    projects. prefer: kinds that fit the work at hand, put a little higher. The database must already be open."""
    words = terms(query)
    if not words:
        return []
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM memories WHERE status='active'")]
    rows = [r for r in rows if r["value"] not in skip and (
        r["scope"] == "project" and not memo.visible(r, bucket, project_id) if others
        else _seen(r, bucket, project_id, goal_id, task_ids, wide))]
    match = _relevance(rows, words)
    for number, close in meaning.matches(query, rows).items():        # other words, same thing
        match[number] = max(match.get(number, 0), close) + (0.2 if number in match else 0)

    def score(r: dict) -> float:
        here = 1.0 if project_id not in (None, bucket) and r["project_id"] == project_id else 0.0
        tagged = 0.5 if set(words) & set(terms(r["keywords"] or "")) else 0.0
        return (2 * match[r["id"]] + here + _WHERE.get(r["scope"], 0) + tagged + float(r["confidence"] or 0)
                + (0.4 if r["kind"] in prefer else 0) + 0.5 * _fresh(r["updated_at"]))

    out, used = [], 0
    said = [alike.parts(re.sub(r"^- |^#\d+ (?:\[\w+\] )?", "", re.sub(r"^- ", "", x))) for x in skip.splitlines() if len(x) > 20]
    for r in sorted((r for r in rows if r["id"] in match), key=lambda r: (score(r), r["id"]), reverse=True):
        mine = alike.parts(r["value"])
        if any(alike.same(mine, other) for other in said):
            continue
        said.append(mine)
        used += len(r["value"])
        if len(out) >= limit or (out and used > chars):
            break
        out.append(r)
    return out
