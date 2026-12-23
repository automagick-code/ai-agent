"""The questions the app forces: when a task closes, and before old results are cut.

The answers are forced into a fixed JSON shape by llama-server, so the format cannot be wrong."""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request

from agent_memory import db, tasks

from . import context_budget, grounded, items, keeping, memo, projects, today
from .options import Options

SYSTEM = ("You keep the memory of an agent that forgets everything between prompts. Save only what a later "
          "step or job would really need: exact names, paths, line numbers, commands that work. Plain short "
          "sentences. Never copy command output. Do not write the date: it is saved by itself.")
LEVELS = ("keep: goal = only about this job: what you found, checked or concluded while doing it (two files are the same, a "
          "review's result, what was read). project = would help someone doing a DIFFERENT job in this project: how to run "
          "it, where things are, a decision. always = true in every project. If unsure between two, take the shorter.")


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


_WIN_PATH = re.compile(r"\b[A-Za-z]:\\[^\s\"'<>|*?]+")


def slashes(text: str) -> str:
    """C:\\rec\\monday.m4a -> C:/rec/monday.m4a in a question whose answer must be JSON. 12-21: held to valid JSON, the model cannot write a lone
    backslash; "\\m" is no JSON escape, so it was forced to another letter ("C:\\rec\\monday" came back as "C:<return>ec<tab>hursday"). Windows takes both."""
    return _WIN_PATH.sub(lambda m: m[0].replace("\\", "/"), str(text or ""))


def asker(port: int, think: bool = False, tokens: int = 1500, budget: int = 0):
    """A function (question, shape) -> answer, using the loaded model. think: it may reason first (slower, tokens must leave room for it).
    budget: thinking is cut off after so many tokens (12-22: 6 of 73 plan questions thought until the time was up)."""
    def ask(question: str, shape: dict, system: str = "") -> dict:
        body = {"messages": [{"role": "system", "content": f"{system or SYSTEM}\n{today.say()}"}, {"role": "user", "content": slashes(question)}],
                "max_tokens": tokens, "stream": False, "chat_template_kwargs": {"enable_thinking": think},
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": shape}}}
        if think and budget:
            body["thinking_budget_tokens"] = budget
        request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                         data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=ASK_SECONDS) as response:
            return json.loads(json.loads(response.read())["choices"][0]["message"]["content"])
    return ask


def plan_asker(port: int):
    """For the plan the user looks at: thinking stops after 1200 tokens (about 30 s). Without the limit it ran into the time limit of 120 s (12-22 18:48)."""
    try:
        return asker(port, True, 6000, 1200)
    except TypeError:                                 # a stand-in that knows only asker(port)
        return asker(port)


def loop_asker(port: int):
    """For the loops (core/loops): (question, shape, system, think). Small questions at once, the few that need judgment with a short think."""
    try:
        fast, slow = asker(port, False, 2500), asker(port, True, 5000, 900)
    except TypeError:
        fast = slow = asker(port)
    return lambda question, shape, system="", think=False: (slow if think else fast)(question, shape, system)


def deep_asker(port: int):
    """For the few questions worth thinking about (which pieces, in what order): 12-21 with the real model 16/20 right without, 19/20 with."""
    try:
        return asker(port, True, 6000)
    except TypeError:                                 # a stand-in that knows only asker(port)
        return asker(port)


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


GOOD = ("Most tasks leave nothing behind: an empty list is the normal, right answer. Save something only if a person doing a DIFFERENT job next month "
        "would do it wrong or lose time without that sentence, and could not see it at a glance.\n"
        "Worth it: \"The app reads ai-base/config/memory.db; agent_memory/data/memory.db is an old empty copy.\" \"Port 8765 stays taken for some seconds after a restart.\"\n"
        "NOT worth it: what this job did or how it went (\"all tests pass\", \"file was restored\", \"memory updated\"), how your own tools work, where you found "
        "something, anything a saved item says in other words.")


def settings(job):
    return getattr(job, "opt", None) or Options({})


def _root(job) -> str:
    project = projects.get(job.project_id)
    return (project or {}).get("root_path") or ""


def _seen(job) -> str:
    """Everything the tools really answered in this job, and what the user wrote."""
    with db.conn() as c:
        rows = c.execute("SELECT summary, content FROM events WHERE goal_id=? ORDER BY id DESC LIMIT 120", (job.goal_id,)).fetchall()
    return "\n".join([str(job.title), str(job.request), *(f"{r['summary']}\n{r['content']}" for r in rows)])


def refuse(job, text: str, seen: str, own: bool = True) -> str:
    """Why the app does not save this by itself, or ""."""
    if keeping.result(text):
        return "only says how this job went"
    if own and keeping.own_tools(text):
        return "is about your own tools"
    missing = keeping.unseen(text, seen)
    if missing:
        return "names what was not seen in this job: " + ", ".join(missing[:4])
    invented = grounded.invented(text, _root(job))
    return "names files that do not exist: " + ", ".join(invented[:4]) if invented else ""


def review(job, also_done, finding: str, learned: str = "") -> str:
    """Asked just before the current task is closed. Returns one line saying what changed.
    learned: what the model wrote down itself; it is filed here with the rest, so it is saved once and for long enough."""
    learned = " ".join(str(learned or "").split())
    active = tasks.get_active(job.goal_id) if job.goal_id else None
    if not job.ask or not active or getattr(job, "no_save", False):      # the user said: save nothing
        if learned and not getattr(job, "no_save", False):
            return items.apply(job.file, {"op": "add", "type": "lesson", "text": learned}, job.goal_id, items.keep_both)
        return ""
    from . import tasktree
    closing = [active["id"], *tasktree.closable(job.goal_id, active["id"], also_done)]
    own, saved = _candidates(job, closing, f"{active['title']} {finding} {learned}")
    with db.conn() as c:
        steps = c.execute("SELECT summary FROM events WHERE task_id=? AND archived_at IS NULL "
                          "ORDER BY id DESC LIMIT 15", (active["id"],)).fetchall()
        count = c.execute("SELECT COUNT(*) FROM events WHERE task_id=? AND archived_at IS NULL", (active["id"],)).fetchone()[0]
    opt = settings(job)
    if not own and not learned and count < int(opt("memory.after")):          # a small task: nothing worth a question
        return ""
    saved = {i: r for i, r in saved.items() if not keeping.yours(r)}
    question = "\n".join(
        [f"Task just finished: {active['title']}", f"Result: {finding}"]
        + ([f"Learned (your own words; put it in new if a later job needs it): {learned}"] if learned else []) + ["", "What was done:"]
        + ["- " + r["summary"] for r in reversed(steps)]
        + ["", "Notes of this task:"] + ([items.line(r) for r in own.values()] or ["(none)"])
        + ["", "Similar saved items:"] + ([items.line(r) for r in saved.values()] or ["(none)"])
        + ["", "old: for each note above, drop it or say how far to keep it (task = only this task, parent, "
           "goal, project, always). For a similar saved item answer only if this job PROVED it wrong: drop.",
           f"new: at most {opt('memory.new')}. " + GOOD, LEVELS, "replaces = the #id it makes out of date, "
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
        seen = _seen(job) if answer.get("new") else ""
        for new in (answer.get("new") or [])[:int(opt("memory.new"))]:
            if not str(new.get("text", "")).strip():
                continue
            no = refuse(job, str(new["text"]), seen)
            if no:
                done.append(f"not saved, it {no}: {' '.join(str(new['text']).split())[:90]}")
                continue
            number = new.get("replaces")
            replaces = number in own or number in saved
            if new.get("keep") == "task":          # that task is closing: one level up, or it is lost
                new = dict(new, keep="parent")
            # never written over: the new one is added and the old one is put away, so it can come back
            args = dict(new, op="add", replaces=number if replaces else None)
            said = items.apply(job.file, args, job.goal_id, items.decider(job.ask))
            done.append(said.split("\n")[0].rstrip("."))
    except Exception as exc:          # a failed question must never stop the job
        return f"(Memory question failed: {str(exc)[:200]})"
    return "Memory: " + "; ".join(done) + "." if done else ""


def asker_here(port: int):
    """Asks inside the running conversation: same start of the prompt, so nothing is read again, and the model has really seen all of it."""
    def ask(messages: list, specs: list, question: str) -> str:
        body = {"messages": messages + [{"role": "user", "content": question}], "tools": specs, "stream": False, "max_tokens": 4000,
                "id_slot": 0, "chat_template_kwargs": {"enable_thinking": False}}
        request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=400) as response:
            return json.loads(response.read())["choices"][0]["message"].get("content") or ""
    return ask


HANDOVER = """[check] This is an automatic note from the app, NOT the user. The conversation is nearly full. After your answer, everything above is removed except the user's first and newest message, the last few results and what you write now. Do not call a tool.

Look at the goal, the task you are on, your notes and the saved memories. Then write what you need to go straight on WITHOUT doing any of this work again. Use exactly these headings, with short lines that start with "- ":

NOW: what you were in the middle of, and the very next step.
DONE: what is finished, and what you checked with its outcome.
KNOWN: what you worked out and will need again: exact names, paths, line numbers, commands that work. If you read code or text to understand something, say how it works in one or two sentences, so that you never have to read it again.
FAILED: what did not work, and why.
SAVE: only what will still help in a DIFFERENT job, later. Each line starts with [project] or [always]. Not what is saved already, not results of this job, not how your tools work. Usually there is nothing.

Write only what you can see above. Never guess a path or a name: leave it out."""
_HEADS = ("NOW", "DONE", "KNOWN", "FAILED", "SAVE")


def handover(job, messages: list, specs: list) -> tuple[str, list[str]]:
    """Before a cut: (the model's own notes for going on, what went to memory). ("", []) = it did not work, use the older way."""
    here = getattr(job, "ask_here", None)
    if not here:
        return "", []
    try:
        said = str(here(job.trim(messages), specs, HANDOVER)).strip()
    except Exception:
        return "", []
    said = re.sub(r"(?m)^[#*\s]*(NOW|DONE|KNOWN|FAILED|SAVE)[*\s]*:?[*]*", r"\1:", said)
    parts = re.split(r"(?m)^(NOW|DONE|KNOWN|FAILED|SAVE):", said)
    found = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if not found.get("NOW") or not (found.get("DONE") or found.get("KNOWN")):
        return "", []
    saved = []
    if not getattr(job, "no_save", False):
        seen = "\n".join(f"{m.get('content')} {json.dumps(m.get('tool_calls') or '')}" for m in messages)
        for keep, text in re.findall(r"(?mi)^\s*[-*]\s*\[(project|always)\]\s*(.{12,})$", found.get("SAVE", ""))[:3]:
            no = refuse(job, text, seen)
            if no:
                saved.append(f"Not saved, it {no}: {text.strip()[:120]}")
                continue
            try:
                answer = items.apply(job.file, {"op": "add", "type": "fact", "text": text.strip(), "keep": keep.lower(), "source": "notes before a cut"},
                                     job.goal_id, items.keep_both)
                saved.append(f"{answer.splitlines()[0]} {text.strip()}")
            except Exception:              # one that cannot be saved must not lose the rest
                continue
    notes = "\n".join(f"{h}:\n{found[h]}" for h in _HEADS[:4] if found.get(h))
    job.noted.update(m.get("tool_call_id") for m in messages if m["role"] == "tool")
    return notes + "\n(You wrote this yourself from the full conversation. Rely on it; do not look up again what it answers.)", saved


STOCK = """[check] This is an automatic note from the app, NOT the user. You have done {count} steps on: {task}
Take stock, then you go on. Do not call a tool now. Answer with exactly these headings, short lines that start with "- ":

FOUND: what you know now and will need again: exact names, paths, line numbers, how something works in one sentence. Only what you saw above and did not note yet. Nothing: leave it empty.
PARTS: only if this turned out to hold separate pieces of work that each need their own looking into (a question to answer, a thing to find out, a part to build): 2 to 6 short titles, in order. Not what is done. Not single tool calls. Otherwise leave it empty.
NEXT: the one next step."""


def stock(job, messages: list, specs: list) -> str:
    """During long work: notes on what was found, and steps of its own for what turned out to be bigger. Returns a message for the
    model, or "". The model does not have to think of it: it never did by itself."""
    opt, here = settings(job), getattr(job, "ask_here", None)
    count, job.since = getattr(job, "since", 0), 0
    if not here or job.goal_id is None:
        return ""
    active = tasks.get_active(job.goal_id)
    try:
        said = str(here(job.trim(messages), specs, STOCK.format(count=count, task=active["title"] if active else job.title[:300])))
    except Exception:                       # never stop the work for this
        return ""
    said = re.sub(r"(?m)^[#*\s]*(FOUND|PARTS|NEXT)[*\s]*:?[*]*", r"\1:", said)
    cut = re.split(r"(?m)^(FOUND|PARTS|NEXT):", said)
    found = {cut[i]: cut[i + 1] for i in range(1, len(cut) - 1, 2)}
    lines = lambda key: [x.strip() for x in re.findall(r"(?m)^\s*(?:[-*]|\d+[.)])\s+(.{4,})$", found.get(key, ""))
                         if not re.match(r"\W*(?:none|nothing|n/?a|empty|\(none\))\b", x.strip(), re.I)]
    out, seen = [], "\n".join(str(m.get("content")) for m in messages)
    if not getattr(job, "no_save", False):
        for text in lines("FOUND")[:5]:
            if keeping.unseen(text, seen):
                continue                    # it names something that stands nowhere above
            try:
                answer = items.apply(job.file, {"op": "add", "type": "note", "text": text, "keep": "task", "source": "taking stock"}, job.goal_id, items.keep_both)
                out += [f"Noted: {text}"] if answer.startswith("Saved") else []
            except Exception:
                continue
    parts, rows = lines("PARTS")[:6], job.rows()
    depth = next((r["depth"] for r in rows if active and r["id"] == active["id"]), -1) + 1
    known = {" ".join(r["title"].lower().split()) for r in rows}
    parts = [p.rstrip(".") for p in parts if " ".join(p.lower().rstrip(".").split()) not in known]
    if len(parts) >= 2 and opt("memory.split") and depth < int(opt("memory.deep")) and (active or not rows):
        try:
            (job.split if active else job.plan)(parts)
            out.append(("This task now has steps of its own:" if active else "This job now has a task list:") + "\n" + job.plan_text())
        except Exception:
            pass
    if not out:
        return ""
    return ("[check] This is an automatic note from the app, NOT the user. It wrote down what you said:\n" + "\n".join(out)
            + "\nGo on with the task marked [NOW]. Call finish_task with what you found as soon as it is done; you then come back to the task above it.")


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
                         f"matter later (what the user wants, decisions, facts, next steps), or nothing. {LEVELS}\n\n{text}", CHAT)
        for note in (answer.get("items") or [])[:6]:
            if str(note.get("text", "")).strip():
                if refuse(job, str(note["text"]), "\n".join(str(m.get("content")) for m in messages)):
                    continue
                items.apply(job.file, dict(note, op="add", source="earlier chat"), job.goal_id, items.decider(job.ask))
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
                items.apply(job.file, dict(note, op="add", type="note", keep="task"), job.goal_id, items.keep_both)
    except Exception:                  # the cut goes ahead; it names what it removed
        pass
