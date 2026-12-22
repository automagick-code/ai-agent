"""The steps of a job and the tool calls made for them. A step is a task of the existing task list, plus what stands here."""
from __future__ import annotations

import json

from agent_memory import db, tasks

from .. import tasktree

_made: set[str] = set()
DROPPED = "dropped: "


def open_db() -> None:
    """The database must already be pointed at (see memo.open_db)."""
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS wp_jobs (goal_id INTEGER PRIMARY KEY, chat TEXT, message TEXT, kept INTEGER DEFAULT 0, created_at TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS wp_steps (task_id INTEGER PRIMARY KEY, kind TEXT, sure TEXT, answer TEXT, proof TEXT, refused INTEGER DEFAULT 0, by_app INTEGER DEFAULT 0)")
        c.execute("CREATE TABLE IF NOT EXISTS wp_calls (id INTEGER PRIMARY KEY, goal_id INTEGER, task_id INTEGER, chat TEXT, number INTEGER, tool TEXT, what TEXT, sig TEXT, "
                  "goal TEXT, ok INTEGER, changed INTEGER DEFAULT 0, gist TEXT, folded INTEGER DEFAULT 0, created_at TEXT)")
        c.execute("CREATE INDEX IF NOT EXISTS wp_calls_chat ON wp_calls (chat, number)")
        have = {r[1] for r in c.execute("PRAGMA table_info(wp_calls)")}
        for column in ("found", "kept"):              # the rails (12-17): what was reported, and what is kept of the answer
            if column not in have:
                c.execute(f"ALTER TABLE wp_calls ADD COLUMN {column} TEXT")


# ---------- jobs ----------
def job(goal_id: int, chat: str, message: str) -> None:
    with db.conn() as c:
        c.execute("INSERT OR REPLACE INTO wp_jobs (goal_id, chat, message, created_at) VALUES (?,?,?,?)", (goal_id, chat, message[:20000], db.now()))


def message(goal_id) -> str:
    with db.conn() as c:
        row = c.execute("SELECT message FROM wp_jobs WHERE goal_id=?", (goal_id,)).fetchone()
    return row["message"] if row else ""


def amend(goal_id: int, more: str) -> None:
    """The user asked for more in the middle of a job (in the answer to a question): it belongs to the request from here on."""
    with db.conn() as c:
        c.execute("UPDATE wp_jobs SET message=message || ? WHERE goal_id=?", (f"\n(The user added: {more[:1500]})", goal_id))


def unfinished(chat: str) -> int | None:
    """This chat's newest job that still has open steps."""
    with db.conn() as c:
        row = c.execute("SELECT j.goal_id FROM wp_jobs j WHERE j.chat=? AND EXISTS (SELECT 1 FROM tasks t JOIN wp_steps s ON s.task_id=t.id "
                        "WHERE t.goal_id=j.goal_id AND t.status!='done') ORDER BY j.goal_id DESC", (chat,)).fetchone()
    return row["goal_id"] if row else None


# ---------- steps ----------
def steps(goal_id) -> list[dict]:
    """In order: id, n, kind, title, status, sure, answer, proof, refused."""
    if goal_id is None:
        return []
    with db.conn() as c:
        rows = c.execute("SELECT t.id, t.title, t.status, t.priority, s.kind, s.sure, s.answer, s.proof, s.refused, s.by_app FROM tasks t JOIN wp_steps s ON s.task_id=t.id "
                         "WHERE t.goal_id=? ORDER BY t.priority DESC, t.id", (goal_id,)).fetchall()
    return [dict(r, n=i, done=r["status"] == "done") for i, r in enumerate(rows, 1)]


def add(goal_id: int, kind: str, title: str, after: dict | None = None, offset: int = 1, by_app: bool = False) -> int:
    """after: the step it comes behind (else at the end)."""
    have = steps(goal_id)
    if after:
        later = [s for s in have if s["priority"] < after["priority"]]
        room = after["priority"] - (later[0]["priority"] if later else after["priority"] - 1000)
        priority = after["priority"] - min(offset, max(room - 1, 1))
    else:
        priority = (have[-1]["priority"] if have else 100_000) - 100
    task_id = tasks.add_task(goal_id, title[:400], priority=priority)
    with db.conn() as c:
        c.execute("DELETE FROM wp_calls WHERE task_id=?", (task_id,))       # numbers of deleted tasks are used again
        c.execute("INSERT OR REPLACE INTO wp_steps (task_id, kind, sure, answer, proof, refused, by_app) VALUES (?,?,'','','',0,?)", (task_id, kind, int(by_app)))
    return task_id


def reorder(goal_id: int, ids: list[int]) -> None:
    """The steps stand in this order from now on (a loop puts its next round in front of its own step)."""
    with db.conn() as c:
        c.executemany("UPDATE tasks SET priority=? WHERE id=? AND goal_id=?", [(100_000 + 100 * (len(ids) - i), n, goal_id) for i, n in enumerate(ids)])


def retitle(task_id: int, title: str) -> None:
    with db.conn() as c:
        c.execute("UPDATE tasks SET title=? WHERE id=?", (" ".join(title.split())[:400], task_id))


def close(step: dict, answer: str, proof: str, sure: str) -> None:
    with db.conn() as c:
        c.execute("UPDATE wp_steps SET answer=?, proof=?, sure=? WHERE task_id=?", (answer, proof, sure, step["id"]))
    tasktree.close(step["id"], " ".join(answer.split())[:400])


def add_answer(task_id: int, more: str) -> None:
    """12-20: the user's reply at a decision point, added to the ask step that asked (the app had closed it already)."""
    with db.conn() as c:
        c.execute("UPDATE wp_steps SET answer=COALESCE(answer, '') || ? WHERE task_id=?", ("\n" + more, task_id))


def refuse(task_id: int) -> int:
    with db.conn() as c:
        c.execute("UPDATE wp_steps SET refused=refused+1 WHERE task_id=?", (task_id,))
        return c.execute("SELECT refused FROM wp_steps WHERE task_id=?", (task_id,)).fetchone()["refused"]


# ---------- calls ----------
def call(goal_id, task_id, chat: str, number: int, tool: str, what: str, sig: str, goal: str, ok: bool, changed: bool, gist: str) -> None:
    with db.conn() as c:
        c.execute("DELETE FROM wp_calls WHERE chat=? AND number=?", (chat, number))
        c.execute("INSERT INTO wp_calls (goal_id, task_id, chat, number, tool, what, sig, goal, ok, changed, gist, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (goal_id, task_id, chat, number, tool, what[:300], sig, goal[:300], int(ok), int(changed), gist[:600], db.now()))


def job_calls(goal_id) -> list[dict]:
    with db.conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM wp_calls WHERE goal_id=? ORDER BY number", (goal_id,))]


def calls(task_id) -> list[dict]:
    with db.conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM wp_calls WHERE task_id=? ORDER BY number", (task_id,))]


def of_chat(chat: str) -> dict[int, dict]:
    with db.conn() as c:
        return {r["number"]: dict(r) for r in c.execute("SELECT * FROM wp_calls WHERE chat=? ORDER BY id", (chat,))}


def keep(chat: str, number: int, found: str, text: str) -> None:
    """What stays of a tool answer once it was reported (or kept by the app). The full answer is not sent again."""
    with db.conn() as c:
        c.execute("UPDATE wp_calls SET found=?, kept=? WHERE chat=? AND number=?", (found, text[:4000], chat, number))


def kept(goal_id) -> list[dict]:
    """Every call of a job with what was kept of it, in order."""
    with db.conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM wp_calls WHERE goal_id=? AND kept IS NOT NULL ORDER BY number", (goal_id,))]


def fold(chat: str, numbers) -> None:
    with db.conn() as c:
        c.executemany("UPDATE wp_calls SET folded=1 WHERE chat=? AND number=?", [(chat, n) for n in numbers])


def forget_after(chat: str, count: int) -> None:
    """The chat's history is shorter than what is noted (it was edited, or could not be read): later numbers will be used again."""
    with db.conn() as c:
        c.execute("UPDATE wp_calls SET chat='' WHERE chat=? AND number>?", (chat, count))


def signature(name: str, args: dict) -> str:
    return name + json.dumps({k: v for k, v in args.items() if k not in ("goal", "why")}, sort_keys=True, ensure_ascii=False)[:1500]
