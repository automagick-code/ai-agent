"""Full-text search across tasks, events, and memories.

Returns results matching any word from the query, sorted by
most words matched first, then newest first, limited to *limit* rows.
"""

from agent_memory import db


def search_all(query: str, limit: int = 20) -> list[dict]:
    """Search tasks, events, and memories for *query*.

    Returns a list of::

        {"type": "task"|"event"|"memory", "id": int, "text": str}

    Search columns:
      - task  : title, result_summary
      - event : summary
      - memory (active only) : value

    The query is split into words. A row matches if it contains *any* word
    (case-insensitive). Results are ranked by number of unique words matched
    (descending), then by created_at descending, then capped at *limit*.
    """
    if not query or not query.strip():
        return []

    # Split into unique lowercase words
    words = list(dict.fromkeys(w.lower() for w in query.split() if w))
    if not words:
        return []

    with db.conn() as c:
        return _search_words(c, words, limit)


def _search_words(c, words: list[str], limit: int) -> list[dict]:
    """Perform the actual search using LIKE and rank by word count."""
    results: list = []  # (type, id, text, created_at, word_count)

    # --- Tasks ---
    # count_expr appears twice (SELECT list and ORDER BY), so each word needs
    # 2 (SELECT) + 2 (WHERE) + 2 (ORDER BY) = 6 params, in SQL-text order.
    task_conds_list = []
    for w in words:
        task_conds_list.append("(LOWER(t.title) LIKE ? OR LOWER(t.result_summary) LIKE ?)")

    if task_conds_list:
        count_expr = " + ".join(
            f"(CASE WHEN LOWER(t.title) LIKE ? THEN 1 ELSE 0 END + CASE WHEN LOWER(t.result_summary) LIKE ? THEN 1 ELSE 0 END)"
            for _ in words
        )
        task_select_params = []
        for w in words:
            task_select_params.extend([f"%{w}%", f"%{w}%"])
        task_where_params = []
        for w in words:
            task_where_params.extend([f"%{w}%", f"%{w}%"])
        task_order_params = list(task_select_params)
        task_params = task_select_params + task_where_params + task_order_params
        sql = (
            "SELECT 'task', t.id, "
            "COALESCE(NULLIF(t.title,''), t.result_summary), "
            "t.created_at, "
            f"{count_expr} "
            "FROM tasks t "
            f"WHERE {' OR '.join(task_conds_list)} "
            "GROUP BY t.id "
            f"ORDER BY {count_expr} DESC, t.created_at DESC"
        )
        rows = c.execute(sql, task_params).fetchall()
        for r in rows:
            results.append(("task", r[1], r[2], r[3], int(r[4])))

    # --- Events ---
    # count_expr appears twice (SELECT and ORDER BY), each with 1 LIKE, so each
    # word needs 1 (SELECT) + 1 (WHERE) + 1 (ORDER BY) = 3 params.
    event_conds_list = []
    for w in words:
        event_conds_list.append("LOWER(e.summary) LIKE ?")

    if event_conds_list:
        count_expr = " + ".join(
            f"CASE WHEN LOWER(e.summary) LIKE ? THEN 1 ELSE 0 END" for _ in words
        )
        event_params = []
        for w in words:
            event_params.extend([f"%{w}%", f"%{w}%", f"%{w}%"])  # SELECT, WHERE, ORDER BY
        sql = (
            "SELECT 'event', e.id, e.summary, e.created_at, "
            f"{count_expr} "
            "FROM events e "
            f"WHERE {' OR '.join(event_conds_list)} "
            "GROUP BY e.id "
            f"ORDER BY {count_expr} DESC, e.created_at DESC"
        )
        rows = c.execute(sql, event_params).fetchall()
        for r in rows:
            results.append(("event", r[1], r[2], r[3], int(r[4])))

    # --- Memories (active only) ---
    mem_conds_list = []
    for w in words:
        mem_conds_list.append("LOWER(m.value) LIKE ?")

    if mem_conds_list:
        count_expr = " + ".join(
            f"CASE WHEN LOWER(m.value) LIKE ? THEN 1 ELSE 0 END" for _ in words
        )
        mem_params = []
        for w in words:
            mem_params.extend([f"%{w}%", f"%{w}%", f"%{w}%"])  # SELECT, WHERE, ORDER BY
        sql = (
            "SELECT 'memory', m.id, m.value, m.created_at, "
            f"{count_expr} "
            "FROM memories m "
            "WHERE m.status='active' AND "
            f"{' OR '.join(mem_conds_list)} "
            "GROUP BY m.id "
            f"ORDER BY {count_expr} DESC, m.created_at DESC"
        )
        rows = c.execute(sql, mem_params).fetchall()
        for r in rows:
            results.append(("memory", r[1], r[2], r[3], int(r[4])))

    # Sort by word_count desc, then created_at desc, then cap
    results.sort(key=lambda x: (x[4], x[3]), reverse=True)
    results = results[:limit]

    return [{"type": r[0], "id": r[1], "text": r[2]} for r in results]
