"""The questions the app forces: when a task closes, and before old results are cut.

The answers are forced into a fixed JSON shape by llama-server, so the format cannot be wrong."""
from __future__ import annotations

import hashlib
import json
import urllib.request

from agent_memory import db, tasks

from . import context_budget, items, memo

SYSTEM = ("You keep the memory of an agent that forgets everything between prompts. Save only what a later "
          "step or job would really need: exact names, paths, line numbers, commands that work. Plain short "
          "sentences. Never copy command output.")


def _shape(**properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties)}


TEXT, NUMBER = {"type": "string"}, {"type": "integer"}
CLOSE = _shape(
    old={"type": "array", "items": _shape(id=NUMBER, keep={"type": "string", "enum": ["drop", *items.KEEPS]})},
    new={"type": "array", "maxItems": 3, "items": _shape(
        type={"type": "string", "enum": list(items.KIND)}, text=TEXT, keywords=TEXT,
        keep={"type": "string", "enum": list(items.KEEPS)}, sure={"type": "string", "enum": list(items.SURE)},
        replaces=NUMBER, clashes=NUMBER)})
CHAT = _shape(items={"type": "array", "maxItems": 6, "items": _shape(
    type={"type": "string", "enum": ["fact", "decision", "preference", "rule", "next", "lesson"]}, text=TEXT,
    keywords=TEXT, keep={"type": "string", "enum": ["task", "goal", "project", "always"]})})
NOTES = _shape(notes={"type": "array", "maxItems": 6, "items": _shape(text=TEXT, source=TEXT, keywords=TEXT)})


ASK_SECONDS = 120


def asker(port: int):
    """A function (question, shape) -> answer, using the loaded model."""
    def ask(question: str, shape: dict) -> dict:
        body = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}],
                "max_tokens": 1500, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": shape}}}
        request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                         data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=ASK_SECONDS) as response:
            return json.loads(json.loads(response.read())["choices"][0]["message"]["content"])
    return ask


def _candidates(job, closing: list, about: str) -> tuple[dict, dict]:
    """(this task's own notes, similar saved items), each id -> row."""
    project = memo.open_db(job.file)
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM memories WHERE status='active'").fetchall()]
    own = {r["id"]: r for r in rows if r["scope"] == "task" and r["task_id"] in closing}
    wanted = memo.words(about)
    scored = [(len(wanted & memo.words(f"{r['value']} {r['keywords'] or ''}")), r["id"], r) for r in rows
              if r["id"] not in own and memo.visible(r, project, job.project_id) and r["scope"] in ("project", "global")
              and r["kind"] not in ("preference", "constraint")]
    best = sorted((x for x in scored if x[0] >= 2), key=lambda x: x[:2], reverse=True)[:6]
    return own, {i: r for _n, i, r in best}


def review(job, also_done, finding: str) -> str:
    """Asked just before the current task is closed. Returns one line saying what changed."""
    active = tasks.get_active(job.goal_id) if job.goal_id else None
    if not job.ask or not active or getattr(job, "no_save", False):      # the user said: save nothing
        return ""
    from . import tasktree
    closing = [active["id"], *tasktree.closable(job.goal_id, active["id"], also_done)]
    own, saved = _candidates(job, closing, f"{active['title']} {finding}")
    with db.conn() as c:
        steps = c.execute("SELECT summary FROM events WHERE task_id=? AND archived_at IS NULL "
                          "ORDER BY id DESC LIMIT 15", (active["id"],)).fetchall()
    question = "\n".join(
        [f"Task just finished: {active['title']}", f"Result: {finding}", "", "What was done:"]
        + ["- " + r["summary"] for r in reversed(steps)]
        + ["", "Notes of this task:"] + ([items.line(r) for r in own.values()] or ["(none)"])
        + ["", "Similar saved items:"] + ([items.line(r) for r in saved.values()] or ["(none)"])
        + ["", "old: for each note above, drop it or say how far to keep it (task = only this task, parent, "
           "goal, project, always). For a similar saved item answer only if it is wrong or useless: drop.",
           "new: at most 3 things a later job would need, or none. replaces = the #id it makes out of date, "
           "else 0. clashes = the #id it disagrees with when you cannot tell which is right, else 0."])
    try:
        answer = job.ask(question, CLOSE)
        done = []
        for entry in answer.get("old") or []:
            number, keep = entry.get("id"), entry.get("keep")
            if keep == "drop" and (number in own or number in saved):
                items.apply(job.file, {"op": "drop", "id": number}, job.goal_id)
                done.append(f"dropped #{number}")
            elif number in own and keep in items.KEEPS and keep != "task":
                items.apply(job.file, {"op": "update", "id": number, "keep": keep}, job.goal_id)
                done.append(f"kept #{number} ({keep})")
        for new in (answer.get("new") or [])[:3]:
            if not str(new.get("text", "")).strip():
                continue
            number = new.get("replaces")
            replaces = number in own or number in saved
            if new.get("keep") == "task":          # that task is closing: one level up, or it is lost
                new = dict(new, keep="parent")
            args = dict(new, op="update" if replaces else "add", id=number if replaces else None, replaces=None)
            try:
                done.append(items.apply(job.file, args, job.goal_id).rstrip("."))
            except ValueError:          # it replaces an item that was just dropped: save it as new
                done.append(items.apply(job.file, dict(new, op="add"), job.goal_id).rstrip("."))
    except Exception as exc:          # a failed question must never stop the job
        return f"(Memory question failed: {str(exc)[:200]})"
    return "Memory: " + "; ".join(done) + "." if done else ""


def _chat_to_memory(job, messages: list) -> None:
    """Older talk may be dropped soon: ask once what in it is worth keeping."""
    key = f"noted:{job.goal_id}"
    seen = set((db.get_setting(key) or "").split())
    older = {hashlib.sha1(str(m["content"]).encode("utf-8", "replace")).hexdigest()[:12]: m for m in messages[:-6]
             if m["role"] in ("user", "assistant") and len(str(m.get("content") or "")) > 80
             and not str(m["content"]).startswith(("[app note]", "[check]"))}
    fresh = {k: m for k, m in older.items() if k not in seen}
    if not fresh:
        return
    room = max(job.ctx * 3 // 2, 6000)
    text = "\n".join(f"{m['role']}: {str(m['content']).split('__NOTE__')[0][:2000]}" for m in fresh.values())[-room:]
    try:
        answer = job.ask("This older conversation may soon be removed. Keep only what was stated or decided and will "
                         f"matter later (what the user wants, decisions, facts, next steps), or nothing.\n\n{text}", CHAT)
        for note in (answer.get("items") or [])[:6]:
            if str(note.get("text", "")).strip():
                items.apply(job.file, dict(note, op="add", source="earlier chat"), job.goal_id)
        db.set_setting(key, " ".join(sorted(seen | set(fresh))))
    except Exception:                  # asked again with the next message, not at every step
        job.chat_failed = True


def before_cut(job, messages: list, specs: list) -> None:
    """When the context is nearly full, ask for notes on what is about to leave."""
    if not job.ask or not job.ctx or context_budget.estimate(messages, specs) < job.ctx * job.cut_at:
        return
    if job.goal_id is not None and not (getattr(job, "chat_failed", False)
                                           or getattr(job, "no_save", False)):
        _chat_to_memory(job, messages)
    results = [m for m in messages if m["role"] == "tool"][:-context_budget.KEEP_RESULTS]
    fresh = [m for m in results if m.get("tool_call_id") not in job.noted
             and len(str(m.get("content", ""))) > context_budget.SHORT + 60]
    if not fresh:
        return
    job.noted.update(m.get("tool_call_id") for m in fresh)
    names = context_budget._calls(messages)
    room = max(job.ctx * 3 // 2, 6000)          # characters: about half the context
    each = max(room // len(fresh), 600)
    text = "\n\n".join(f"--- {names.get(m.get('tool_call_id'), 'result')} ---\n{str(m['content'])[:each]}"
                       for m in fresh)[:room]
    try:
        answer = job.ask(f"Goal: {job.title}\n{job.plan_text()}\n\nThese results are about to leave the "
                         f"conversation. Note what you still need.\n\n{text}", NOTES)
        for note in (answer.get("notes") or [])[:6]:
            if str(note.get("text", "")).strip():
                items.apply(job.file, dict(note, op="add", type="note", keep="task"), job.goal_id)
    except Exception:                  # the cut goes ahead; it names what it removed
        pass
