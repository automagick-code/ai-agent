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
    task_conds_list = []
    task_where_params = []
    for w in words:
        task_conds_list.append("(LOWER(t.title) LIKE ? OR LOWER(t.result_summary) LIKE ?)")
        task_where_params.extend([f"%{w}%", f"%{w}%"])

    if task_conds_list:
        count_expr = " + ".join(
            f"(CASE WHEN LOWER(t.title) LIKE ? THEN 1 ELSE 0 END + CASE WHEN LOWER(t.result_summary) LIKE ? THEN 1 ELSE 0 END)"
            for w in words
        )
        # Each word: WHERE uses 2 params, ORDER BY uses 4 (2 CASEs × 2 LIKEs each)
        # Total params: 2 per word (WHERE) + 4 per word (ORDER BY) = 6 per word
        task_params = []
        for w in words:
            task_params.extend([f"%{w}%", f"%{w}%"])       # WHERE
            task_params.extend([f"%{w}%", f"%{w}%",        # ORDER BY count_expr
                                 f"%{w}%", f"%{w}%"])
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
    event_conds_list = []
    event_where_params = []
    for w in words:
        event_conds_list.append("LOWER(e.summary) LIKE ?")
        event_where_params.append(f"%{w}%")

    if event_conds_list:
        count_expr = " + ".join(
            f"CASE WHEN LOWER(e.summary) LIKE ? THEN 1 ELSE 0 END" for w in words
        )
        # Each word: WHERE uses 1 param, ORDER BY uses 1 param = 2 per word
        event_params = []
        for w in words:
            event_params.append(f"%{w}%")  # WHERE
            event_params.append(f"%{w}%")  # ORDER BY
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
    mem_where_params = []
    for w in words:
        mem_conds_list.append("LOWER(m.value) LIKE ?")
        mem_where_params.append(f"%{w}%")

    if mem_conds_list:
        count_expr = " + ".join(
            f"CASE WHEN LOWER(m.value) LIKE ? THEN 1 ELSE 0 END" for w in words
        )
        # Each word: WHERE uses 1 param, ORDER BY uses 1 param = 2 per word
        mem_params = []
        for w in words:
            mem_params.append(f"%{w}%")  # WHERE
            mem_params.append(f"%{w}%")  # ORDER BY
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
