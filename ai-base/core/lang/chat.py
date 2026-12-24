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
from . import clock, engine, tools, top, workflows

_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/][^\s\"'<>|*?,;]*|(?<![\w:])/(?:[\w.\-]+/)*[\w.\-]+")
KEEP = 40                                             # finished jobs kept for reading


def on(plan) -> bool:
    return bool(plan.opt("lang.way") in ("new", "mine") and plan.chat and getattr(plan, "desk", None))


def sorter(plan):
    """Who sorts a message to the pieces: the two of the new way, or all of his design."""
    if plan.opt("lang.way") == "mine":
        from . import sort
        return sort
    return top


def folder(plan, message: str) -> Path:
    """Where the job works: a folder he names, the one of the job before in this chat, the project of the chat, a folder of his that holds what he names, or the first of his folders that is not the app."""
    for m in _PATH.findall(message):
        p = Path(m.rstrip(".:)"))
        for q in (p, p.parent):
            if q.is_dir() and q != Path(q.anchor):
                return q
    listed = [Path(r) for r in getattr(getattr(plan.desk, "access", None), "roots", None) or [] if Path(r).is_dir()]
    mine = [r for r in listed if not Path(plan.base).resolve().is_relative_to(r.resolve())]      # the app's own folder is no place for his things
    names = set(re.findall(r"[\w\-]+\.\w{1,5}\b", message.lower())) | {w for m in re.findall(r"\b(?:folder|in|from|of)\s+(?:the\s+|my\s+)?([\w\-]{3,})|([\w\-]{3,})\s+folder\b", message.lower()) for w in m if w}

    def holds(r: Path) -> bool:
        try:
            return any(p.name.lower() in names for p in r.iterdir())
        except OSError:
            return False
    last = next((Path(e["folder"]) for e in reversed(_get(plan, "earlier", [])) if e.get("folder")), None)
    if last and last.is_dir() and (holds(last) or not any(holds(r) for r in mine)):
        return last
    root = plan._proot()
    if root and Path(root).is_dir():
        return Path(root)
    for r in mine:
        if holds(r):
            return r
    if mine:
        return mine[0]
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
    if job.d.get("workflow"):
        workflows.give_up(plan.base, job.d["workflow"]["name"])
    done = [x["what"] for x in job.tray["did"] if x.get("ok")]
    return "Stopped. The job does not go on." + (f" Done so far: {'; '.join(done)}. Say undo that to take it back." if done else " Nothing was changed.")


_LIST = re.compile(r"^\W*(?:what(?:'s| is| do i have)?|show(?: me)?|list)\b.{0,30}\b(?:on the clock|reminders?|scheduled|planned for later)\b", re.I)
_FORGET = re.compile(r"^\W*(?:forget|drop|delete|remove|cancel|stop)\s+(?:the\s+)?(?:reminder|clock|alarm|number|nr\.?|no\.?)?\s*#?(\d{1,4})\W*$", re.I)


def on_the_clock(plan, message: str) -> str:
    """The app's own words about the clock: the list, and dropping one. "" = not about that."""
    forget = _FORGET.match(message)
    if forget:
        gone = clock.drop(plan.base, int(forget[1]))
        return f"Dropped: {clock.says(gone)}" if gone else f"There is no number {forget[1]} on the clock." if clock.rows(plan.base) or "clock" in message.lower() or "remind" in message.lower() else ""
    if _LIST.match(message):
        rows = clock.rows(plan.base)
        return "On the clock:\n" + "\n".join(f"- {clock.says(e)}" for e in rows) + f"\n\nSay **forget {rows[0]['id']}** to drop one." if rows else "Nothing is on the clock."
    return ""


ABOUT_ME = ("You are the helper of the app Local Agent, running on the user's own Windows PC with a local model; nothing he writes leaves the PC, except what you look up on the web when he allows it. "
            "What you can do for him: find things out (in his files, on this PC, on the web) and say what to do; get things done (write, change, repair, sort, convert, install after a yes), and undo them; remind him or do something later or again and again.")


def talk(plan, message: str, unclear: bool = False) -> str:
    """Small talk, a question about the talk itself or about the app, or a question back: one short answer, no job."""
    before = [f"{'He' if who == 'user' else 'You'}: {' '.join(text.split())[:900]}" for who, text in (getattr(plan, "talk", None) or [])[-14:]]
    ask = (f"{ABOUT_ME}\n\n" + ("The talk so far:\n" + "\n".join(before) + "\n\n" if before else "") + f"He writes now: \"\"\"{message[:3000]}\"\"\"\n\n"
           + ("It is not clear what he wants. - answer: one short, friendly question that finds it out; name two or three things he could mean when the talk or his words give a hint." if unclear else
              "- answer: answer him like a friendly person, short, in the language he writes in. What was said in the talk above you know; what you do not know, say so. You did nothing for this message: never say that you did, looked up or changed something."))
    try:
        got = plan.ask_lang(ask, {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}, "", False)
    except Exception:
        return ""
    return str(got.get("answer") or "").strip() if isinstance(got, dict) else ""


_POINTS = re.compile(r"\b(?:it|its|that|this|these|those|them|they|both|same|the (?:two|three|numbers?|figures?|results?|list|answer|first|second|last|other)|das|beides?|die|sie|es)\b", re.I)


def begin(plan, message: str) -> bool:
    """True = plan.say_now holds the reply. False = not its business."""
    home = Path(plan.base) / "config" / "lang"
    waits = _get(plan, "waits", "")
    want = workflows.called(plan.base, message)
    if waits and want and not want["there"]:          # the clock may not answer a question that was put to him
        plan.say_now = "I did not start it: in this chat a question still waits for your answer."
        return True
    if not waits and (said := workflows.talk(plan.base, message) or on_the_clock(plan, message)):
        plan.say_now = said
        return True
    if waits and Path(waits).is_file():
        job = _job(plan, Path(waits))
        engine.answer(job, message)
        _finish(plan, job, workflows.run(job, job.d["workflow"]) if job.d.get("workflow") else sorter(plan).run(job, job.d["message"]))
        return True
    earlier = _get(plan, "earlier", [])
    home.mkdir(parents=True, exist_ok=True)
    job = _job(plan, home / f"{re.sub(r'[^A-Za-z0-9_-]', '', plan.chat)[:40]}-{time.strftime('%m%d%H%M%S')}{time.time_ns() // 1000 % 1000000:06d}.json", folder(plan, message), message)
    if want:
        place = workflows.get(plan.base, want["name"]).get("folder") or ""
        if place and Path(place).is_dir():
            job.d["folder"], job.root = place, Path(place)
        job.d["message"], job.d["chat"], job.d["workflow"] = message, plan.chat, want
        job.d["point"] = tools.checkpoint(job.box, f"job {time.strftime('%m%d%H%M%S')}")
        job.save()
        _finish(plan, job, workflows.run(job, want))
        return True
    name = workflows.wants_keep(message)
    if name is not None:
        last = next((engine.Job(None, path=Path(e["job"])) for e in reversed(earlier) if e.get("job") and Path(e["job"]).is_file()), None)
        try:
            if not last:
                raise ValueError("there is no planned job in this chat that could be kept")
            job.root = Path(last.d["folder"]) if last.d.get("folder") else None
            name = workflows.keep(plan.base, last.d["plans"], name, s=engine.State(job, job.d["root"], "keep"), message=last.d.get("message") or "")
            plan.say_now = f"It is kept.\n\n{workflows.show(workflows.get(plan.base, name))}\n\nSay **run {name}** to do it again, or **run {name} every Monday at 9** to put it on the clock."
        except ValueError as exc:
            plan.say_now = f"I could not keep that: {exc}."
        job.path.unlink(missing_ok=True)
        return True
    here = [e["wish"] for e in earlier if e.get("folder") and e["folder"] == job.d.get("folder") and not e.get("undone")][-3:]
    job.d["before"] = here                            # what he said before still holds (12-23: "dont mention the money", and two messages later it stood in the shorter version)
    job.d["told"] = [{"wish": e["wish"], "text": e["text"].split("\n\n**Sources")[0]} for e in earlier[-3:] if e.get("text") and not e.get("undone") and _POINTS.search(message)]
    job.d["message"], job.d["clock"], job.d["chat"] = message, True, plan.chat
    plan_ = sorter(plan).rows(job, message, [f"- He asked: {e['wish'][:300]}\n  What came out: {e['text'][:400]}" for e in earlier[-2:]])
    kinds = [r["piece"] for r in plan_]
    if "undo" in kinds and len(kinds) == 1:
        plan.say_now = _undo(plan, job, earlier)
        if not plan.say_now and earlier:
            plan.say_now = "There is nothing to undo: nothing was changed in this chat" + (" since the last undo." if any(e.get("undone") for e in earlier) or "undo" in str(earlier[-1].get("wish")).lower() else ".")
        return bool(plan.say_now)
    if not any(k in sorter(plan).WORK for k in kinds):
        job.path.unlink(missing_ok=True)
        said = talk(plan, message, "ask" in kinds)
        if not said:
            return False                              # the older way
        _set(plan, "earlier", [*earlier, {"wish": message[:600], "text": said[:800], "folder": "", "point": ""}][-6:])
        plan.say_now = said
        return True
    job.d["plan_before"] = _get(plan, "plan_before", None)
    job.d["point"] = tools.checkpoint(job.box, f"job {time.strftime('%m%d%H%M%S')}")
    job.save()
    _finish(plan, job, sorter(plan).run(job, message))
    for old in [p for p in sorted(home.glob("*-*.json"), key=lambda p: p.stat().st_mtime)[:-KEEP] if '"state": "waiting"' not in p.read_text(encoding="utf-8", errors="replace")]:
        old.unlink(missing_ok=True)
    return True


def _finish(plan, job: engine.Job, out: dict) -> None:
    plan.lang_trail = trail(job)
    if out["is"] == "waiting":
        _set(plan, "waits", str(job.path))
        plan.lang_pick = [str(c) for c in out.get("choices") or []][:6]
        plan.say_now = out["question"] + (f"\n\n({' / '.join(out['choices'])})" if out.get("choices") else "")
        return
    _set(plan, "waits", "")
    if job.d.get("plans"):                            # "save that as a workflow" means this one
        _set(plan, "plan_before", job.d["plans"])
    earlier = _get(plan, "earlier", [])
    _set(plan, "earlier", [*earlier, {"wish": job.d["message"][:600], "text": out["text"][:800], "job": str(job.path) if job.d.get("plans") else "", "folder": job.d.get("folder") or "", "point": job.d.get("point") or "" if any(d["changes"] for d in out["done"]) else ""}][-6:])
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
    said = " ".join(x for x in re.split(r"(?<=[.!?])\s+", str(said)) if not re.search(r"^Took back everything since|op back", x)).strip()      # the inner number and the inner command are nothing for him
    return f"It is as it was before \"{last['wish'][:160]}\". {said}"


def trail(job: engine.Job) -> str:
    """What ran, for whoever opens it."""
    rows = []
    for root in job.d.get("roots") or []:
        for t in engine.trail(root):
            rows.append(f"{'  ' * t['level']}{t['piece'].replace('_', ' ')} > {t['step'].replace('_', ' ')}: {t['out']}" + (f" ({t['s']:g} s)" if t["s"] >= 1 else "") + (f"  {' '.join(str(t['note']).split())[:140]}" if t["note"] else ""))
    return "\n".join(rows)
