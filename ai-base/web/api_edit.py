"""The Memory page's editor: saved items, and the goals and tasks."""
from __future__ import annotations

from core import cutlog, goals, items, lessons, memo, projects, tasktree
from agent_memory import db

ALIKE = 0.7            # this share of the same words = probably the same item twice


def _duplicates(rows: list) -> dict:
    """id -> the older item it looks like."""
    found, seen = {}, []
    for r in rows:
        words = memo.words(r["value"])
        for number, other in seen:
            if words and len(words & other) / len(words | other) >= ALIKE:
                found[r["id"]] = number
                break
        seen.append((r["id"], words))
    return found


def _about(r: dict, names: dict) -> str:
    """The rest of the record, in a few words."""
    parts = [names.get(r["project_id"], "")] if r["scope"] != "global" else []
    parts.append(f"sure {round(float(r['confidence'] or 0) * 100)}%")
    if r["source"]:
        parts.append(f"from {r['source']}")
    if r["expires_at"]:
        parts.append(f"until {r['expires_at'][:10]}")
    if r["clashes"]:
        parts.append(f"disagrees with #{r['clashes']}")
    return " · ".join(p for p in parts if p)


def _view(app) -> dict:
    goals.open_for(app.base, "")                 # points memory at this app's database
    memo.open_db(app.base)
    names = {p["id"]: p["name"] for p in projects.listing()}
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM memories WHERE status='active' ORDER BY id")]
    same = _duplicates(rows)
    out = [dict(_short(r, names), keep="always" if r["scope"] == "global" else r["scope"],
                in_goal=r["goal_id"] is not None, like=same.get(r["id"]), about=_about(r, names)) for r in rows]
    with db.conn() as c:
        gone = [dict(r) for r in c.execute("SELECT * FROM memories WHERE status!='active' "
                                           "ORDER BY updated_at DESC, id DESC LIMIT 200")]
        heads = {r["id"]: {"title": r["title"][:200], "project": r["project_id"] if r["project_id"] in names else None}
                 for r in c.execute("SELECT id, title, project_id FROM goals")}
    flags = lessons.get(app.base)
    return {"items": out, "goal_names": heads, "old": [_short(r, names) for r in gone], "types": list(items.KIND),
            "goals": tasktree.goals(100), "projects": [{"id": k, "name": v} for k, v in names.items()],
            "pins": flags["pins"], "off": flags["off"]}


def _short(r: dict, names: dict) -> dict:
    """What the short row needs: type, text, where it belongs."""
    return {"id": r["id"], "type": items.NAME.get(r["kind"], r["kind"]), "text": r["value"], "status": r["status"],
            "project": r["project_id"] if r["project_id"] in names and r["scope"] != "global" else None,
            "goal": r["goal_id"], "sent": r["last_accessed_at"] or ""}


def _history(number: int) -> list:
    """This item's older versions and what replaced it, oldest first."""
    with db.conn() as c:
        get = lambda i: c.execute("SELECT id, value, status, created_at, updated_at, supersedes FROM memories WHERE id=?",
                                  (i,)).fetchone()
        chain, row, seen = [], get(number), set()
        while row and row["id"] not in seen:              # walk back to the first version
            seen.add(row["id"])
            chain.insert(0, dict(row))
            row = get(row["supersedes"]) if row["supersedes"] else None
        row = c.execute("SELECT id FROM memories WHERE supersedes=?", (number,)).fetchone()
        while row and row["id"] not in seen:              # and forward to the newest
            seen.add(row["id"])
            chain.append(dict(get(row["id"])))
            row = c.execute("SELECT id FROM memories WHERE supersedes=?", (row["id"],)).fetchone()
    return chain if len(chain) > 1 else []


def item_get(app, req):
    """Every field of one saved item, with names instead of numbers, and its history."""
    _view(app)
    number = int(req["query"].get("id") or 0)
    with db.conn() as c:
        row = c.execute("SELECT * FROM memories WHERE id=?", (number,)).fetchone()
        if not row:
            raise ValueError(f"There is no saved item #{number}.")
        row = dict(row)
        name = lambda sql, i: (c.execute(sql, (i,)).fetchone() or [""])[0] if i is not None else ""
        row["project_name"] = name("SELECT name FROM projects WHERE id=?", row["project_id"])
        row["goal_title"] = name("SELECT title FROM goals WHERE id=?", row["goal_id"])
        row["task_title"] = name("SELECT title FROM tasks WHERE id=?", row["task_id"])
    if row["project_name"] in projects.NOT_REAL:
        row["project_name"] = "everywhere"
    row["type"] = items.NAME.get(row["kind"], row["kind"])
    flags = lessons.get(app.base)
    row["pinned"], row["off"] = row["value"] in flags["pins"], row["value"] in flags["off"]
    return {"item": row, "history": _history(number), "types": list(items.KIND)}


def cuts_get(app, req):
    return {"cuts": list(reversed(cutlog.read(app.base / "config", str(req["query"].get("chat", "")))))}


def _item(app, b: dict) -> None:
    number = int(b.get("id", 0))
    if b.get("drop"):
        items.apply(app.base, {"op": "drop", "id": number})
        return
    with db.conn() as c:
        row = c.execute("SELECT goal_id FROM memories WHERE id=? AND status='active'", (number,)).fetchone()
    if not row:
        raise ValueError(f"There is no saved item #{number}.")
    change = {"op": "update", "id": number}
    if str(b.get("text") or "").strip():
        change["text"] = str(b["text"])
    if b.get("type") in items.KIND:
        change["type"] = b["type"]
    items.apply(app.base, change)
    keep = b.get("keep")
    if keep in ("project", "always") or (keep == "goal" and row["goal_id"] is not None):
        scope = "global" if keep == "always" else keep
        with db.conn() as c:
            c.execute("UPDATE memories SET scope=?, task_id=NULL WHERE id=?", (scope, number))


def _forget(c, where: str, ids: list) -> None:
    """Unhook everything that points at goals or tasks which are going away."""
    marks = ",".join("?" * len(ids))
    c.execute(f"UPDATE memories SET status='archived', archived_at=? WHERE status='active' AND scope IN "
              f"('goal','task') AND {where} IN ({marks})", [db.now(), *ids])
    c.execute(f"UPDATE memories SET {where}=NULL WHERE {where} IN ({marks})", ids)
    c.execute(f"DELETE FROM events WHERE {where} IN ({marks})", ids)
    c.execute(f"DELETE FROM continuations WHERE {where} IN ({marks})", ids)


def _below(goal_id: int, task_id: int) -> list:
    found = [task_id]
    for r in tasktree.rows(goal_id):          # reading order: parents come first
        if r["parent"] in found:
            found.append(r["id"])
    return found


def _task(b: dict) -> None:
    number = int(b.get("id", 0))
    with db.conn() as c:
        row = c.execute("SELECT goal_id FROM tasks WHERE id=?", (number,)).fetchone()
    if not row:
        raise ValueError("That task is gone.")
    goal_id = row["goal_id"]
    if b.get("delete"):
        ids = _below(goal_id, number)
        with db.conn() as c:
            _forget(c, "task_id", ids)
            for task_id in reversed(ids):
                c.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    elif "done" in b:
        ids = _below(goal_id, number) if b["done"] else [number]
        with db.conn() as c:
            c.execute(f"UPDATE tasks SET status=? WHERE id IN ({','.join('?' * len(ids))})",
                      ["done" if b["done"] else "created", *ids])
    elif str(b.get("title") or "").strip():
        with db.conn() as c:
            c.execute("UPDATE tasks SET title=? WHERE id=?", (str(b["title"]).strip(), number))
    tasktree.advance(goal_id)


def _goal(b: dict) -> None:
    number = int(b.get("id", 0))
    if b.get("delete"):
        with db.conn() as c:
            tasks_ = [r["id"] for r in c.execute("SELECT id FROM tasks WHERE goal_id=? ORDER BY id DESC", (number,))]
            if tasks_:
                _forget(c, "task_id", tasks_)
            _forget(c, "goal_id", [number])
            for task_id in tasks_:            # newest first: subtasks go before their parents
                c.execute("DELETE FROM tasks WHERE id=?", (task_id,))
            c.execute("DELETE FROM goals WHERE id=?", (number,))
    elif str(b.get("title") or "").strip():
        with db.conn() as c:
            c.execute("UPDATE goals SET title=? WHERE id=?", (str(b["title"]).strip(), number))


def edit_get(app, req):
    return _view(app)


def edit_post(app, req):
    b = req["body"]
    _view(app)
    if b.get("item"):
        _item(app, b["item"])
    if b.get("task"):
        _task(b["task"])
    if b.get("goal"):
        _goal(b["goal"])
        if b["goal"].get("delete"):
            goals.forget_goal(app.base, int(b["goal"]["id"]))
    return _view(app)


ROUTES = {("GET", "/api/memory/edit"): edit_get, ("POST", "/api/memory/edit"): edit_post,
          ("GET", "/api/memory/item"): item_get, ("GET", "/api/memory/cuts"): cuts_get}
