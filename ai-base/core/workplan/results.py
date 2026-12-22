"""Durable results (12-20, user's memory plan): the app, not the model, keeps the outcome of jobs that find something out
(research, advise, investigate, analyze) and shows the best matches to later jobs, in any chat.

Three kinds of memory, chosen by code:
- throwaway: what tools return (search hits, pages, reads): never saved here.
- step to step: what a step hands back (done): kept in the job (wp_steps), shown as results above / WHAT IS KNOWN.
- durable: one card per finished job of the kinds above: the question, the outcome, the sources, the date. Here.

Cards with a project stay while the project is used (asleep after 90 days without use: matched only inside the project).
Cards without a project are "loose": removed after 30 days nobody matched them. A newer card on the same question
replaces the older (kept as history, never matched). At most 3 matches, above a minimum score.
Bench runs keep their cards apart (scope "bench"), so one test never sees another's."""
from __future__ import annotations

import datetime
import math
import re

from agent_memory import db

KINDS = ("research", "advise", "investigate", "analyze", "built")   # built (12-21): what a job made, where, how to use it
LOOSE_DAYS, ASLEEP_DAYS = 30, 90
MATCH_MIN, MATCH_MAX = 0.3, 3
_STOP = set("""a an the and or but if of to in on at for with from by as is are was were be been being it its this that these those
there here what which who whom whose when where why how do does did can could should would will shall may might must i me my we
our you your he she they them their not no yes so than then too very just only also about into over under again more most some any
each other such own same both all few out up down off tell show give make find look please help use using want need get got like
one two new now c users ghost playground""".split())


def _today() -> str:
    return datetime.date.today().isoformat()


def open_db() -> None:
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS wp_results (id INTEGER PRIMARY KEY, project_id INTEGER, scope TEXT DEFAULT '', job TEXT, "
                  "question TEXT, answer TEXT, sources TEXT, words TEXT, created_at TEXT, last_used TEXT, replaced_by INTEGER, "
                  "asleep INTEGER DEFAULT 0)")


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9+#.-]{2,}", str(text or "").lower().replace("_", " ")) if w.strip(".-") not in _STOP}


def _score(a: set[str], b: set[str]) -> float:
    common = a & b
    if len(common) < 2:
        return 0.0
    return len(common) / math.sqrt(len(a) * len(b))


def save(job: str, question: str, answer: str, sources: list[str], project_id=None, scope: str = "") -> int:
    """A card for a finished job. Replaces older cards on the same question (same project, same scope)."""
    open_db()
    if job not in KINDS or len(str(answer or "").strip()) < 20:
        return 0
    have = words(question)
    now = _today()
    with db.conn() as c:
        cur = c.execute("INSERT INTO wp_results (project_id, scope, job, question, answer, sources, words, created_at, last_used) "
                        "VALUES (?,?,?,?,?,?,?,?,?)", (project_id, scope, job, str(question)[:1500], str(answer)[:3000],
                                                      "\n".join(dict.fromkeys(sources))[:1500], " ".join(sorted(have)), now, now))
        new = cur.lastrowid or c.execute("SELECT MAX(id) FROM wp_results").fetchone()[0]
        rows = c.execute("SELECT id, words FROM wp_results WHERE id<>? AND replaced_by IS NULL AND scope=? AND "
                         "COALESCE(project_id, 0)=COALESCE(?, 0)", (new, scope, project_id)).fetchall()
        for r in rows:
            if _score(have, set(str(r["words"]).split())) >= 0.6:
                c.execute("UPDATE wp_results SET replaced_by=? WHERE id=?", (new, r["id"]))
    return new


def match(message: str, project_id=None, scope: str = "") -> list[dict]:
    """The best few cards for a request (newest wins a tie). Asleep projects only match inside themselves."""
    open_db()
    tidy()
    want = words(message)
    if not want:
        return []
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM wp_results WHERE replaced_by IS NULL AND scope=?", (scope,)).fetchall()]
    ranked = []
    for r in rows:
        same = project_id is not None and r["project_id"] == project_id
        if r["asleep"] and not same:
            continue
        score = _score(want, set(str(r["words"]).split()) | words(r["answer"][:400]) & want) + (0.15 if same else 0.0)
        if score >= MATCH_MIN:
            ranked.append((score, r["created_at"], r))
    ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
    out = [r for _, _, r in ranked[:MATCH_MAX]]
    if out:
        with db.conn() as c:
            c.executemany("UPDATE wp_results SET last_used=? WHERE id=?", [(_today(), r["id"]) for r in out])
    return out


def add_reply(result_id: int, reply: str) -> None:
    """12-20: the user's choice at the decision point belongs to the outcome: the next job must not ask again."""
    open_db()
    with db.conn() as c:
        c.execute("UPDATE wp_results SET answer=SUBSTR(answer || ?, 1, 4000) WHERE id=?",
                  ("\nuser chose: " + " ".join(str(reply).split())[:600], int(result_id)))


def tidy(today: str | None = None) -> None:
    """Loose cards nobody matched for 30 days go; projects without use for 90 days fall asleep (nothing of theirs is deleted)."""
    day = datetime.date.fromisoformat(today or _today())
    old = (day - datetime.timedelta(days=LOOSE_DAYS)).isoformat()
    sleepy = (day - datetime.timedelta(days=ASLEEP_DAYS)).isoformat()
    with db.conn() as c:
        c.execute("DELETE FROM wp_results WHERE project_id IS NULL AND last_used < ?", (old,))
        c.execute("DELETE FROM wp_results WHERE project_id IS NULL AND replaced_by IS NOT NULL AND created_at < ?", (old,))
        for r in c.execute("SELECT project_id, MAX(last_used) AS used FROM wp_results WHERE project_id IS NOT NULL GROUP BY project_id").fetchall():
            c.execute("UPDATE wp_results SET asleep=? WHERE project_id=?", (1 if r["used"] < sleepy else 0, r["project_id"]))


def forget_scope(scope: str) -> None:
    open_db()
    with db.conn() as c:
        c.execute("DELETE FROM wp_results WHERE scope=?", (scope,))


def listing(limit: int = 200) -> list[dict]:
    open_db()
    with db.conn() as c:
        return [dict(r) for r in c.execute("SELECT id, project_id, job, question, answer, created_at, last_used, replaced_by, asleep "
                                           "FROM wp_results WHERE scope='' ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def delete(result_id: int) -> bool:
    open_db()
    with db.conn() as c:
        return c.execute("DELETE FROM wp_results WHERE id=?", (int(result_id),)).rowcount > 0


def shown(cards: list[dict]) -> str:
    """For the note: each card short, with its date; fast-changing topics get checked again."""
    out = []
    for r in cards:
        where = "this project" if r.get("project_id") else "no project"
        out.append(f"- {r['created_at']} ({r['job']}, {where}): Q: {' '.join(str(r['question']).split())[:200]}\n"
                   f"  A: {' '.join(str(r['answer']).split())[:1400]}" + (f"\n  sources: {' '.join(str(r['sources']).split())[:300]}" if r.get("sources") else ""))
    return "\n".join(out)
