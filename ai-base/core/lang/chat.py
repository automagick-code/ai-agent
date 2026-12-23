"""The language in the chat, behind the setting lang.way. A message goes in, the app's own reply comes out; a question to the user is the reply, and his next message is the answer: the job goes on
at the very step it waited in, also after a restart. What is no work (small talk, "what do you mean") goes to the older way."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from agent_memory import db

from .. import live
from . import app as lang_app
from . import engine, tools, top

_PATH = re.compile(r"[A-Za-z]:[\\/][^\s\"'<>|*?,;]*|(?<![\w:])/(?:[\w.\-]+/)*[\w.\-]+")
KEEP = 40                                             # finished jobs kept for reading


def on(plan) -> bool:
    return bool(plan.opt("lang.way") == "new" and plan.chat and getattr(plan, "desk", None))


def folder(plan, message: str) -> Path:
    """Where the job works: the project of the chat, a folder he names, or the agent's own work folder."""
    for m in _PATH.findall(message):
        p = Path(m.rstrip(".:)"))
        for q in (p, p.parent):
            if q.is_dir() and q != Path(q.anchor):
                return q
    root = plan._proot()
    if root and Path(root).is_dir():
        return Path(root)
    work = Path.home() / "AgentWork"
    work.mkdir(parents=True, exist_ok=True)
    return work


def _get(plan, name: str, empty):
    return json.loads(db.get_setting(f"lang:{name}:{plan.chat}") or "null") or empty


def _set(plan, name: str, value) -> None:
    db.set_setting(f"lang:{name}:{plan.chat}", json.dumps(value, ensure_ascii=False) if value else "")


def row(path: str, does: str, title: str) -> str:
    """The live line: the row, how deep a detour is, and what is done right now."""
    deep = path.count("way_out")
    return f"{title}  {'↳ ' * deep}{'(detour) ' if deep else ''}{does}"


def _job(plan, file: Path, root: Path | None = None, wish: str = "") -> engine.Job:
    title = [""]

    def say(text: str) -> None:
        if text.startswith("Get it done: "):
            title[0] = text
        live.say(f"{title[0]}  {text}" if title[0] and not text.startswith("Get it done: ") else text)
    job = engine.Job(None, ask=plan.ask_lang, path=file, stopped=live.stopped, say=say, base=plan.base, opt=plan.opt, on_step=lambda path, does: live.say(row(path, does, title[0] or "Working:")))
    job.d.setdefault("folder", str(root) if root else "")
    job.d["wish"] = job.d["wish"] or wish
    job.root = Path(job.d["folder"]) if job.d["folder"] else None
    job.box = lang_app.box(plan.base, plan.desk, stopped=live.stopped, say=say, project_id=plan.lt.project_id)
    return job


def drop(plan) -> str:
    """Stop, while a job waits for his answer: it does not go on. What was changed stays until he says undo."""
    waits = _get(plan, "waits", "")
    if not waits:
        return ""
    _set(plan, "waits", "")
    job = engine.Job(None, path=Path(waits))
    done = [x["what"] for x in job.tray["did"] if x.get("ok")]
    return "Stopped. The job does not go on." + (f" Done so far: {'; '.join(done)}. Say undo that to take it back." if done else " Nothing was changed.")


def begin(plan, message: str) -> bool:
    """True = plan.say_now holds the reply. False = not its business."""
    home = Path(plan.base) / "config" / "lang"
    waits = _get(plan, "waits", "")
    if waits and Path(waits).is_file():
        job = _job(plan, Path(waits))
        engine.answer(job, message)
        _finish(plan, job, top.run(job, job.d["message"]))
        return True
    earlier = _get(plan, "earlier", [])
    home.mkdir(parents=True, exist_ok=True)
    job = _job(plan, home / f"{re.sub(r'[^A-Za-z0-9_-]', '', plan.chat)[:40]}-{time.strftime('%m%d%H%M%S')}{time.time_ns() // 1000 % 1000000:06d}.json", folder(plan, message), message)
    job.d["message"] = message
    plan_ = top.rows(job, message, [f"- He asked: {e['wish'][:300]}\n  What came out: {e['text'][:400]}" for e in earlier[-2:]])
    kinds = [r["piece"] for r in plan_]
    if "undo" in kinds and len(kinds) == 1:
        plan.say_now = _undo(plan, job, earlier)
        return bool(plan.say_now)
    if not any(k in top.WORK for k in kinds):
        job.path.unlink(missing_ok=True)
        return False
    job.d["point"] = tools.checkpoint(job.box, f"job {time.strftime('%m%d%H%M%S')}")
    job.save()
    _finish(plan, job, top.run(job, message))
    for old in sorted(home.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-KEEP]:
        old.unlink(missing_ok=True)
    return True


def _finish(plan, job: engine.Job, out: dict) -> None:
    plan.lang_trail = trail(job)
    if out["is"] == "waiting":
        _set(plan, "waits", str(job.path))
        plan.say_now = out["question"] + (f"\n\n({' / '.join(out['choices'])})" if out.get("choices") else "")
        return
    _set(plan, "waits", "")
    earlier = _get(plan, "earlier", [])
    _set(plan, "earlier", [*earlier, {"wish": job.d["message"][:600], "text": out["text"][:800], "point": job.d.get("point") or "" if any(d["changes"] for d in out["done"]) else ""}][-4:])
    plan.say_now = out["text"] or "It ended without a result."


def _undo(plan, job: engine.Job, earlier: list) -> str:
    """Back to before the last job that changed something."""
    last = next((e for e in reversed(earlier) if e.get("point")), None)
    if not last:
        return ""
    try:
        said = job.box.execute("undo", {"op": "back", "name": last["point"]})
    except ValueError as exc:
        said = f"I could not put it back: {exc}"
    _set(plan, "earlier", [e for e in earlier if e is not last])
    return f"{said}\n\n(This was: {last['wish'][:200]})"


def trail(job: engine.Job) -> str:
    """What ran, for whoever opens it."""
    rows = []
    for root in job.d.get("roots") or []:
        for t in engine.trail(root):
            rows.append(f"{'  ' * t['level']}{t['piece'].replace('_', ' ')} > {t['step'].replace('_', ' ')}: {t['out']}" + (f" ({t['s']:g} s)" if t["s"] >= 1 else "") + (f"  {' '.join(str(t['note']).split())[:140]}" if t["note"] else ""))
    return "\n".join(rows)
