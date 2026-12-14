"""Durable memory — write, supersede, search, retrieve."""
from agent_memory import db

KINDS = (
    "preference", "constraint", "project_fact", "file_reference",
    "command", "error", "decision", "dependency", "test_result",
    "next_step", "lesson", "tool_fact",
)
SCOPES = ("global", "project", "goal", "task", "tool")

_DEFAULT_RETENTION = {
    "preference": "permanent", "tool_fact": "permanent",
    "error": "task_lived", "test_result": "task_lived", "next_step": "task_lived",
}


def _retention(kind):
    """Return default retention class for a kind."""
    return _DEFAULT_RETENTION.get(kind, "long_lived")


def _scope_scope(scope):
    """Map scope to its id column name."""
    mapping = {"project": "project_id", "goal": "goal_id", "task": "task_id"}
    return mapping.get(scope)


def memory_write(kind: str, key: str, value: str, scope: str = "project",
                 project_id=None, goal_id=None, task_id=None,
                 confidence=0.8, source="agent", evidence: str = "",
                 expires_at=None, keywords: str = "", tool: str = "") -> dict:
    """Write a memory entry. Returns {id, action} where action is created/superseded/duplicate."""
    if kind not in KINDS:
        raise ValueError(f"Invalid kind '{kind}'")
    if scope not in SCOPES:
        raise ValueError(f"Invalid scope '{scope}'")
    scope_col = _scope_scope(scope)
    if scope_col and locals()[scope_col] is None:
        raise ValueError(f"{scope} scope requires {scope_col}")

    ts = db.now()
    with db.conn() as c:
        # Find active memory with same key, scope, and matching ids
        conditions = ["key=?", "scope=?", "status='active'"]
        params = [key, scope]
        if scope_col:
            conditions.append(f"{scope_col}=?")
            params.append(locals()[scope_col])
        where = " AND ".join(conditions)
        old = c.execute(f"SELECT * FROM memories WHERE {where}", params).fetchone()

        if old:
            if str(old["value"]) == value:
                # Duplicate — raise confidence
                new_conf = max(float(old["confidence"]), confidence)
                c.execute(
                    "UPDATE memories SET confidence=?, updated_at=? WHERE id=?",
                    (new_conf, ts, old["id"]),
                )
                return {"id": old["id"], "action": "duplicate"}
            else:
                # Different value — supersede
                c.execute(
                    "UPDATE memories SET status='superseded', updated_at=? WHERE id=?",
                    (ts, old["id"]),
                )
                new_id = _insert_memory(c, kind, key, value, scope, project_id,
                                        goal_id, task_id, confidence, source,
                                        evidence, expires_at, supersedes=old["id"])
                if db.HAS_FTS5:
                    c.execute(
                        "INSERT OR REPLACE INTO memories_fts(rowid, key, value) VALUES (?, ?, ?)",
                        (new_id, key, value),
                    )
                return {"id": new_id, "action": "superseded"}

        # No existing active memory — create new
        new_id = _insert_memory(c, kind, key, value, scope, project_id,
                                goal_id, task_id, confidence, source, evidence, expires_at,
                                keywords, tool)
        if db.HAS_FTS5:
            c.execute(
                "INSERT OR REPLACE INTO memories_fts(rowid, key, value) VALUES (?, ?, ?)",
                (new_id, key, value),
            )
        return {"id": new_id, "action": "created"}


def _insert_memory(c, kind, key, value, scope, project_id, goal_id, task_id,
                   confidence, source, evidence, expires_at, supersedes=None,
                   keywords="", tool=""):
    """Insert a memory row and return its id."""
    ts = db.now()
    retention = _retention(kind)
    cur = c.execute(
        "INSERT INTO memories (kind, key, value, scope, project_id, goal_id, task_id, "
        "confidence, source, evidence, supersedes, retention_class, expires_at, keywords, tool, "
        "created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, key, value, scope, project_id, goal_id, task_id, confidence, source,
         evidence, supersedes, retention, expires_at, keywords, tool, ts, ts),
    )
    return int(cur.lastrowid)


def memory_get(memory_id: int):
    """Get a single memory by id as dict, or None."""
    with db.conn() as c:
        row = c.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
        return dict(row) if row else None


def memory_archive(memory_id: int) -> None:
    """Archive a memory: set status to 'archived' and archived_at."""
    with db.conn() as c:
        c.execute(
            "UPDATE memories SET status='archived', archived_at=? WHERE id=?",
            (db.now(), memory_id),
        )


def memory_search(query: str, project_id=None, goal_id=None, task_id=None, limit=20) -> list:
    """Search active, non-expired memories by query text.

    Uses FTS5 if available, otherwise LIKE on key/value.
    Returns matching memories ordered by scope specificity then newest first.
    Updates last_accessed_at on returned rows.
    """
    with db.conn() as c:
        # Build scope filter
        scope_conditions = ["m.scope='global'"]
        if project_id:
            scope_conditions.append(f"(m.scope='project' AND m.project_id={int(project_id)})")
        if goal_id:
            scope_conditions.append(f"(m.scope='goal' AND m.goal_id={int(goal_id)})")
        if task_id:
            scope_conditions.append(f"(m.scope='task' AND m.task_id={int(task_id)})")
        scope_clause = " OR ".join(scope_conditions)

        if db.HAS_FTS5 and query.strip():
            # Sanitize to alphanumeric words
            import re
            words = re.findall(r'[a-zA-Z0-9]+', query.lower())
            if words:
                fts_query = " OR ".join(f'"{w}"' for w in words)
                rows = c.execute(
                    """SELECT m.* FROM memories m JOIN memories_fts f ON m.id=f.rowid
                       WHERE m.status='active' AND (m.expires_at IS NULL OR m.expires_at > ?)
                       AND (""" + scope_clause + """)
                       AND memories_fts MATCH ?
                       ORDER BY CASE m.scope
                           WHEN 'task' THEN 1 WHEN 'goal' THEN 2 WHEN 'project' THEN 3
                           WHEN 'global' THEN 4 ELSE 5 END, m.created_at DESC
                       LIMIT ?""",
                    (db.now(), fts_query, limit),
                ).fetchall()
            else:
                rows = []
        else:
            # LIKE fallback
            like_pattern = f"%{query}%"
            rows = c.execute(
                """SELECT m.* FROM memories m
                   WHERE m.status='active' AND (m.expires_at IS NULL OR m.expires_at > ?)
                   AND (""" + scope_clause + """)
                   AND (m.key LIKE ? OR m.value LIKE ?)
                   ORDER BY CASE m.scope
                       WHEN 'task' THEN 1 WHEN 'goal' THEN 2 WHEN 'project' THEN 3
                       WHEN 'global' THEN 4 ELSE 5 END, m.created_at DESC
                   LIMIT ?""",
                (db.now(), like_pattern, like_pattern, limit),
            ).fetchall()

        # Update last_accessed_at and return
        result = []
        for r in rows:
            c.execute("UPDATE memories SET last_accessed_at=? WHERE id=?", (db.now(), r["id"]))
            result.append(dict(r))
        return result


def memory_for_context(project_id=None, goal_id=None, task_id=None,
                       max_items=20, max_chars=4000) -> list:
    """Get applicable active memories for context building.

    Deduplicates by key keeping most specific scope. Stops at max_items or max_chars.
    """
    with db.conn() as c:
        scope_conditions = ["m.scope='global'"]
        if project_id:
            scope_conditions.append(f"(m.scope='project' AND m.project_id={int(project_id)})")
        if goal_id:
            scope_conditions.append(f"(m.scope='goal' AND m.goal_id={int(goal_id)})")
        if task_id:
            scope_conditions.append(f"(m.scope='task' AND m.task_id={int(task_id)})")
        scope_clause = " OR ".join(scope_conditions)

        rows = c.execute(
            """SELECT m.* FROM memories m
               WHERE m.status='active' AND (m.expires_at IS NULL OR m.expires_at > ?)
               AND (""" + scope_clause + """)
               ORDER BY CASE m.scope
                   WHEN 'task' THEN 1 WHEN 'goal' THEN 2 WHEN 'project' THEN 3
                   WHEN 'global' THEN 4 ELSE 5 END, m.created_at DESC""",
            (db.now(),),
        ).fetchall()

    # Deduplicate by key: keep most specific scope (first occurrence wins)
    seen_keys = {}
    for r in rows:
        k = r["key"]
        if k not in seen_keys:
            seen_keys[k] = dict(r)

    # Sort by scope specificity then newest
    scope_order = {"task": 1, "goal": 2, "project": 3, "global": 4}
    items = sorted(seen_keys.values(),
                   key=lambda x: (scope_order.get(x["scope"], 5), x["created_at"]),
                   reverse=False)

    # Apply limits
    result = []
    total_chars = 0
    for item in items:
        chars = len(item.get("key", "")) + len(item.get("value", ""))
        if len(result) >= max_items or total_chars + chars > max_chars:
            break
        result.append(item)
        total_chars += chars
    return result
