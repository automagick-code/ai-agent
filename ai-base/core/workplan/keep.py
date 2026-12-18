"""What stays after a job. Saved once, when the job is done, from results that have proof; never in the middle, never from the model's own say-so.
What the user asks to remember is saved by the app at once, in the user's words."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from agent_memory import db, events, tasks

from .. import alike, grounded, items, keeping
from . import kinds

_WISH = re.compile(r"(?:^|[.!?\n]\s*|,\s*(?:and|also)\s+)(?:(?:please|pls|also|and|ok|hey|btw|oh)[,\s]+)*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?(?:always\s+)?"
                   r"remember\s*(?:(?:that|this)\b\s*[:,]?|:)?\s+(?!when\b|how\b|what\b|if\b|the time\b|it\b|me\b|last\b)(?P<a>.{4,400}?)(?=[.!?](?:\s|$)|\n|$)"
                   r"|(?:^|[.!?\n]\s*)(?P<b>from now on,?\s.{4,400}?)(?=[.!?](?:\s|$)|\n|$)", re.I)
_HERE = re.compile(r"\b(?:this|the|our) (?:project|repo|program|app|code)\b|\bhere\b", re.I)
_ASKED = re.compile(r"\b(?:do|did|don'?t) you (?:still )?remember\b", re.I)
_DEAD_TOOL = re.compile(r"\b(?:tool|web|search|internet|command|terminal)\b.{0,40}\b(?:not work|doesn'?t work|not available|unavailable|unreachable|broken|failed|not reachable|can'?t be)\b", re.I)


# ---------- the user's wishes ----------
def wishes(message: str) -> list[str]:
    """What the user asked to remember, in their own words."""
    message = str(message or "")
    out = []
    for m in _WISH.finditer(message):
        text = " ".join((m["a"] or m["b"]).split()).strip(" ,;:")
        if text.lower().startswith("to "):
            text = text[3:]
        if len(text) >= 4 and not _ASKED.search(m[0]):
            out.append(text[0].upper() + text[1:])
    return out[:5]


def save_wish(base: Path, text: str, goal_id=None, message: str = "") -> str:
    here = goal_id if _HERE.search(text) else None
    return items.apply(base, {"op": "add", "type": "preference", "text": text, "keep": "project" if here else "always", "source": "user", "evidence": f"said by the user: {(message or text)[:250]}",
                              "sure": "high"}, here, items.keep_both)


def quoted(text: str, said: str) -> bool:
    """Are these the user's own words (small changes such as I / the user are fine)?"""
    mine, theirs = alike.parts(text), alike.parts(said)
    return len(mine[0]) >= 1 and len(mine[0] - theirs[0]) <= max(0, len(mine[0]) // 5) and mine[1] <= theirs[1]


# ---------- earlier results ----------
def before(step: dict, goal_id) -> list[str]:
    """Was this found out in an earlier job already?"""
    if step["kind"] not in ("web", "find", "understand"):
        return []
    with db.conn() as c:
        rows = c.execute("SELECT t.title, t.completed_at, s.kind, s.answer FROM wp_steps s JOIN tasks t ON t.id=s.task_id JOIN goals g ON g.id=t.goal_id WHERE t.status='done' AND "
                         "s.sure IN ('high','medium') AND s.kind IN ('web','find','understand','check') AND t.goal_id!=? AND g.project_id=(SELECT project_id FROM goals WHERE id=?) "
                         "AND EXISTS (SELECT 1 FROM tasks o WHERE o.goal_id=t.goal_id AND o.status!='done') ORDER BY t.id DESC LIMIT 400",
                         (goal_id or 0, goal_id or 0)).fetchall()
    mine, found = alike.parts(step["title"]), []
    for r in rows:
        score = alike.close(alike.parts(r["title"]), mine)
        if score >= 0.6:
            found.append((score, r))
    found.sort(key=lambda x: x[0], reverse=True)
    return [f"- {str(r['completed_at'])[:10]}, {r['title'][:140]} -> {' '.join(r['answer'].split())[:500]}" for _s, r in found[:2]]


def aged(row: dict, root: str) -> str:
    """A remark when the file a memory talks about changed after it was saved."""
    if not root:
        return ""
    try:
        saved = datetime.datetime.strptime(row["updated_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC).timestamp()
    except (TypeError, ValueError):
        return ""
    for name in grounded._NAME.findall(f"{row['value']} {row.get('source') or ''}")[:4]:
        path = Path(root) / name.replace("\\", "/")
        try:
            if path.is_file() and path.stat().st_mtime > saved + 60:
                return f" [careful: {name} was changed after this was saved]"
        except OSError:
            continue
    return ""


# ---------- after the job ----------
def _files(step: dict) -> str:
    """Where the proof came from."""
    return ", ".join(dict.fromkeys(m[1].strip() for m in re.finditer(r"(?m)^call \d+ (?:read_file|search_files|code|web_fetch|web_search|query_database|run_command|tool) (.+?)(?: \(FAILED\))?$",
                                                                     step["proof"] or "")))[:190]


def candidates(steps: list[dict], root: str) -> list[dict]:
    out = []
    for s in steps:
        text = " ".join(s["answer"].split())
        if s["sure"] not in ("high", "medium") or s["kind"] in ("ask", "write") or len(text) < 25 or _DEAD_TOOL.search(text) or keeping.own_tools(text):
            continue
        if s["kind"] in ("change", "check") and keeping.result(text):
            continue
        out.append(s)
    return out


SHAPE = {"type": "object", "required": ["keep"], "properties": {"keep": {"type": "array", "maxItems": 3, "items": {
    "type": "object", "required": ["step", "text"], "properties": {"step": {"type": "integer"}, "text": {"type": "string"}}}}}}


def after(base: Path, job, steps: list[dict], ask, opt, root: str) -> str:
    """One question for the whole job: which results would help in a different job? The app checks every word of the answer."""
    most, rows = int(opt("memory.new")), candidates(steps, root)
    if not most or not rows or sum(1 for s in steps if s["kind"] in kinds.KINDS) < 2:
        return ""
    question = "\n".join([f"A job is finished: {' '.join(job.title.split())[:500]}", "", "Its results:", *(f"step {s['n']} ({s['kind']}: {s['title'][:120]}): {' '.join(s['answer'].split())[:700]}" for s in rows), "",
                          "Would one of them save time for somebody doing a DIFFERENT job in this project next month, and could that person not see it at a glance? Usually not: then give an empty list.",
                          "Worth it: where something really is, how two parts hang together, a trap, a decision with its reason, a command that works.",
                          "Not worth it: what this job did, that something passed or was written, anything general.",
                          f"At most {most}. step: its number. text: one or two sentences that make sense alone, using only what stands above."])
    try:
        answer = ask(question, SHAPE, "You pick what is worth remembering from finished work. Be strict. Use only what you are given.")
    except Exception:
        return ""
    done = []
    for row in (answer.get("keep") or [])[:most]:
        step, text = next((s for s in rows if s["n"] == row.get("step")), None), " ".join(str(row.get("text") or "").split())
        if not step or len(text) < 20:
            continue
        seen = f"{step['title']}\n{step['answer']}\n{step['proof']}\n{job.title}"
        if keeping.unseen(text, seen) or keeping.result(text) or _DEAD_TOOL.search(text) or grounded.invented(text, root):
            continue
        said = items.apply(base, {"op": "add", "type": "decision" if step["kind"] == "decide" else "fact", "text": text[:600], "keep": "project", "source": _files(step) or f"job {job.goal_id}",
                                  "evidence": " ".join((step["proof"] or "").split())[:300], "sure": "high" if step["sure"] == "high" else "medium"}, job.goal_id, items.decider(ask))
        done.append(f"{said.splitlines()[0]} {text}")
    return "\n".join(done)


def outcome(base: Path, job, steps: list[dict], kept: list[dict]) -> str:
    """One short note of how a finished job ended, written by the app from what really happened (no model). Later jobs find it by search;
    the details of the job are not handed on (12-18: round 1's "all fixed" confused the next run after the files were reset)."""
    changed = list(dict.fromkeys(re.sub(r"^(?:changed|wrote) ", "", c["kept"].splitlines()[0]).split(" (")[0] for c in kept if c.get("found") == "edit" and c["ok"]))
    runs = [c for c in kept if c.get("found") == "run"]
    last = runs[-1]["kept"].splitlines() if runs else []
    ran = next((l.strip() for l in last if re.match(r"Ran \d+", l.strip())), "")
    status = next((l.strip() for l in reversed(last) if re.match(r"(?:OK\b|FAILED)", l.strip())), "")
    said = " ".join(x for x in (ran.split(" in ")[0], status) if x) or (last[0] if last else "")
    changed = ["/".join(re.split(r"[\\/]", c)[-3:]) for c in changed]
    if not changed and not runs:
        return ""
    text = (f"Job of {datetime.date.today().isoformat()}: {' '.join(str(job.title).split())[:200]}. "
            + (f"Changed: {', '.join(changed[:6])}. " if changed else "Nothing was changed. ")
            + (f"Last run: {said.strip()[:120]}." if said else ""))
    try:
        return items.apply(base, {"op": "add", "type": "fact", "text": text[:600], "keep": "project", "source": f"job {job.goal_id} (written by the app)",
                                  "evidence": said[:200] or "the job's steps", "sure": "high"}, job.goal_id, items.keep_both).splitlines()[0] + " " + text
    except Exception:
        return ""


__all__ = ["after", "outcome", "aged", "before", "candidates", "events", "quoted", "save_wish", "tasks", "wishes"]
