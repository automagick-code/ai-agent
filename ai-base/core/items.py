"""The data item: what the model saves, updates and drops with its `memory` tool."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from agent_memory import db, memory, tasks

from . import memo, projects, recall

KIND = {"note": "file_reference", "fact": "project_fact", "tool": "tool_fact", "lesson": "lesson",
        "preference": "preference", "rule": "constraint", "command": "command", "error": "error",
        "decision": "decision", "dependency": "dependency", "test": "test_result", "next": "next_step"}
NAME = {v: k for k, v in KIND.items()}
KEEPS = ("task", "parent", "goal", "project", "always")
SURE = {"high": 0.95, "medium": 0.7, "low": 0.4}


def _words(value) -> str:
    if isinstance(value, str):
        value = value.replace(",", " ").split()
    return " ".join(str(w).strip() for w in value or [] if str(w).strip())[:200]


def _place(keep: str, goal_id) -> tuple[str, dict]:
    """(scope, ids) for how long an item is kept. Without a task list, short ones go to the project."""
    active = tasks.get_active(goal_id) if goal_id else None
    if keep in ("task", "parent") and active:
        task_id = active["id"] if keep == "task" else active["parent_id"]
        if task_id:
            return "task", {"task_id": task_id, "goal_id": goal_id}
        return "goal", {"goal_id": goal_id}
    if keep in ("task", "parent", "goal") and goal_id:
        return "goal", {"goal_id": goal_id}
    return ("global" if keep == "always" else "project"), {}


def _number(value) -> int | None:
    text = str(value or "").lstrip("#")
    return int(text) if text.isdigit() and int(text) else None


def _live(value) -> dict | None:
    """The saved item with this number, if it is still in use."""
    number = _number(value)
    row = memory.memory_get(number) if number else None
    return row if row and row["status"] == "active" else None


def _details(number: int, args: dict) -> None:
    """How sure, the proof, how long it holds, and what it disagrees with."""
    sets: dict = {}
    sure = str(args.get("sure") or "").lower()
    if sure in SURE:
        sets["confidence"] = SURE[sure]
    if args.get("evidence"):
        sets["evidence"] = str(args["evidence"])[:300]
    if str(args.get("days") or "").isdigit() and int(args["days"]):
        until = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=min(int(args["days"]), 3650))
        sets["expires_at"] = until.strftime("%Y-%m-%dT%H:%M:%SZ")
    other = _live(args.get("clashes"))
    if other and other["id"] != number:
        sets["clashes"] = other["id"]
    if sets:
        with db.conn() as c:
            c.execute(f"UPDATE memories SET {', '.join(k + '=?' for k in sets)} WHERE id=?", [*sets.values(), number])


def _replace(number: int, args: dict, keep: str) -> str:
    """The new item takes over from an older one, except when it only holds for this task."""
    old = _live(args.get("replaces"))
    if not old or old["id"] == number:
        return ""
    if keep == "task" and old["scope"] != "task":
        return f" For this task only; #{old['id']} stays for later."
    with db.conn() as c:
        c.execute("UPDATE memories SET status='superseded', updated_at=? WHERE id=?", (db.now(), old["id"]))
        c.execute("UPDATE memories SET supersedes=? WHERE id=?", (old["id"], number))
    return f" It replaces #{old['id']}."


def _plain(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def _close(kind: str, text: str, scope: str, project: int, ids: dict) -> tuple[dict | None, dict | None]:
    """(the same thing already saved, something similar enough to be worth pointing out)."""
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM memories WHERE status='active' AND kind=? AND scope=? "
                                           "ORDER BY id DESC", (kind, scope))]
    rows = [r for r in rows if (scope == "global" or r["project_id"] == project)
            and all(r[k] == v for k, v in ids.items())]
    words = _plain(text)
    same = next((r for r in rows if _plain(r["value"]) == words), None)
    if same:
        return same, None
    overlap = [(len(set(words) & set(_plain(r["value"]))) / (len(set(words) | set(_plain(r["value"]))) or 1), r["id"], r)
               for r in rows]
    best = max(overlap, default=(0, 0, None), key=lambda x: x[:2])
    return None, best[2] if best[0] >= 0.5 else None


def _search(project: int, goal_id, query: str) -> str:
    if not query:
        raise ValueError("Give the words to look for in text.")
    ids, task = [], tasks.get_active(goal_id) if goal_id else None
    while task:
        ids.append(task["id"])
        task = tasks.get_task(task["parent_id"]) if task["parent_id"] else None
    bucket = memo.bucket()
    rows = recall.search(bucket, query, project, goal_id, ids, wide=True, limit=15, chars=6000)
    sent(r["id"] for r in rows)
    return "\n".join(line(r) for r in rows) or "Nothing saved about that."


def apply(base: Path, args: dict, goal_id=None) -> str:
    """One call of the memory tool. Text is never rejected for length."""
    project = memo.open_db(base)
    mine = projects.of_goal(goal_id)     # what is saved during a job belongs to the job's project
    project = mine["id"] if mine else project
    action = str(args.get("op") or "add").lower()
    text = str(args.get("text") or "").strip()
    if action == "search":
        return _search(project, goal_id, text)
    old = None
    if action in ("update", "drop"):
        old = _live(args.get("id"))
        if not old:
            number = str(args.get("id") or "").lstrip("#")
            raise ValueError(f"There is no saved item #{number}. Use the number shown in front of the item.")
    if action == "drop":
        memory.memory_archive(old["id"])
        return f"Dropped #{old['id']}."
    kind_name = str(args.get("type") or (NAME.get(old["kind"]) if old else "note")).lower()
    kind = KIND.get(kind_name, "file_reference")
    tool = str(args.get("tool") or (old or {}).get("tool") or "").strip()
    text = text or (old["value"] if old else "")
    if not text:
        raise ValueError("Give the text to save.")
    if kind == "tool_fact" and tool and not text.startswith(tool + ":"):
        text = f"{tool}: {text}"
    keywords = _words(args.get("keywords")) or (old or {}).get("keywords") or ""
    source = str(args.get("source") or (old or {}).get("source") or "model")[:200]
    if old:
        if text != old["value"]:
            with db.conn() as c:      # keep the old wording as a replaced copy; the number stays the same
                c.execute("INSERT INTO memories (kind, key, value, scope, project_id, goal_id, task_id, source, "
                          "keywords, tool, confidence, evidence, status, created_at, updated_at) SELECT kind, key, "
                          "value, scope, project_id, goal_id, task_id, source, keywords, tool, confidence, evidence, "
                          "'superseded', created_at, ? FROM memories WHERE id=?", (db.now(), old["id"]))
        with db.conn() as c:
            c.execute("UPDATE memories SET kind=?, key=?, value=?, source=?, keywords=?, tool=?, updated_at=? "
                      "WHERE id=?", (kind, text[:200], text, source, keywords, tool, db.now(), old["id"]))
            if args.get("keep") in KEEPS:
                scope, ids = _place(args["keep"], goal_id)
                c.execute("UPDATE memories SET scope=?, goal_id=?, task_id=?, project_id=? WHERE id=?",
                          (scope, ids.get("goal_id"), ids.get("task_id"), project, old["id"]))
        _details(old["id"], args)
        return f"Updated #{old['id']}." + _replace(old["id"], args, str(args.get("keep") or old["scope"]))
    default = ("task" if kind in ("file_reference", "next_step", "test_result", "error")
               else "always" if kind in ("preference", "constraint") else "project")
    keep = args.get("keep") if args.get("keep") in KEEPS else default
    scope, ids = _place(keep, goal_id)
    same, similar = _close(kind, text, scope, project, ids)
    if same:
        with db.conn() as c:          # said twice: surer, not saved twice (and no longer temporary unless said)
            c.execute("UPDATE memories SET confidence=MIN(1.0, confidence+0.1), updated_at=?, expires_at="
                      "CASE WHEN ? THEN expires_at ELSE NULL END WHERE id=?",
                      (db.now(), bool(args.get("days")), same["id"]))
        return f"Already saved as #{same['id']}."
    sure = 0.95 if kind in ("preference", "constraint") else 0.8
    saved = memory.memory_write(kind, text[:200], text, scope=scope, project_id=project, confidence=sure, **ids)
    with db.conn() as c:
        c.execute("UPDATE memories SET keywords=?, tool=?, source=? WHERE id=?", (keywords, tool, source, saved["id"]))
    _details(saved["id"], args)
    note = _replace(saved["id"], args, keep)
    if similar and similar["id"] != saved["id"] and not (args.get("replaces") or args.get("clashes")):
        note += (f" Similar: #{similar['id']} \"{similar['value'][:120]}\". If the new one replaces it, drop that. "
                 "If they disagree and you cannot tell which is right, ask the user.")
    return f"Saved as #{saved['id']}." + note


def line(row: dict) -> str:
    where = f" ({row['source']})" if row.get("source") and row["source"] not in ("agent", "model") else ""
    if where and str(row["value"]).rstrip().endswith(where.strip()):
        where = ""                      # the text already ends with its source: say it once
    unsure = " (unsure)" if float(row.get("confidence") or 1) < 0.6 else ""
    until = f" (until {row['expires_at'][:10]})" if row.get("expires_at") else ""
    return f"#{row['id']} [{NAME.get(row['kind'], row['kind'])}] {row['value']}{where}{unsure}{until}"


def conflicts(project_id) -> list[str]:
    """Pairs of saved items that disagree, for this project. Gone once either one is dropped."""
    bucket = memo.bucket()
    with db.conn() as c:
        pairs = c.execute("SELECT a.id new, b.id old FROM memories a JOIN memories b ON a.clashes=b.id "
                          "WHERE a.status='active' AND b.status='active'").fetchall()
    out = []
    for pair in pairs:
        new, old = memory.memory_get(pair["new"]), memory.memory_get(pair["old"])
        if memo.visible(new, bucket, project_id):
            out.append(f"{line(old)}\n  against {line(new)}")
    return out


def sent(ids) -> None:
    """Remember when each item last went to the model (shown on the Memory page)."""
    ids = list(ids)
    if ids:
        with db.conn() as c:
            c.execute(f"UPDATE memories SET last_accessed_at=? WHERE id IN ({','.join('?' * len(ids))})",
                      [db.now(), *ids])


def branch(goal_id) -> list[str]:
    """Items saved for this goal, or for the current task and the tasks above it."""
    ids, task = [], tasks.get_active(goal_id)
    while task:
        ids.append(task["id"])
        task = tasks.get_task(task["parent_id"]) if task["parent_id"] else None
    marks = ",".join("?" * len(ids)) or "NULL"
    with db.conn() as c:
        rows = c.execute("SELECT * FROM memories WHERE status='active' AND ((scope='goal' AND goal_id=?) OR "
                         f"(scope='task' AND task_id IN ({marks}))) ORDER BY id", [goal_id, *ids]).fetchall()
    sent(r["id"] for r in rows)
    return [line(dict(r)) for r in rows]
