"""STOP HERE UNTIL ... (his wish, 12-25 21:41): a red step that turns green by itself when something is so: a step of any chat is done, a file is there, a command works, or a time has come.
The app looks once a minute, without the model. Then the chat goes on: the open page sends "go on", without a page the app does it. Kept in waits.json, so it outlives a restart."""
from __future__ import annotations

import glob
import logging
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import home, plan_view, procs, projects

log = logging.getLogger(__name__)
_lock = threading.RLock()
KINDS = ("step", "file", "command", "time")
MOST, LONG = 60, 120                                  # waits; seconds a command may take
GONE = ("done", "not needed")


def file(base) -> Path:
    return home.kept(base) / "waits.json"


def rows(base) -> list[dict]:
    with _lock:
        return plan_view.load(file(base), [])


def _save(base, new: list) -> None:
    plan_view.save(file(base), new)


def _step(base, chat: str, item) -> dict | None:
    v = plan_view.load(plan_view.place(base, chat), {})
    if v.get("moved"):                                # the job went on in another chat
        return _step(base, v["moved"], item)
    if not v.get("items"):
        return None
    if item is None:
        left = any(i["stands"] in ("waiting", "open") for i in v["items"])
        return {"short": " ".join(v["said"][0].split())[:70], "number": "", "stands": "open" if left or v["open"] else "not done" if any(i["stands"] == "not done" for i in v["items"]) else "done"}
    return next((i for i in v["items"] if i["id"] == item), None)


def add(base, chat: str, item, args: dict, folder: str = "", now: datetime | None = None) -> dict:
    """item: the step that waits. args: kind and what it needs. ValueError says what is missing."""
    now, kind = now or datetime.now(), str(args.get("kind") or "")
    if kind not in KINDS:
        raise ValueError(f"What does it wait for? One of: {', '.join(KINDS)}.")
    e = {"chat": chat, "item": item, "kind": kind, "at": time.time(), "folder": folder, "tries": 0, "last": ""}
    if kind == "step":
        e["of"], e["step"] = str(args.get("of") or ""), args.get("step")
        found = _step(base, e["of"], e["step"])
        if not found:
            raise ValueError("That step is not there any more.")
        if e["of"] == chat and e["step"] in (item, None):
            raise ValueError("A step can not wait for itself.")
        job = "" if e["of"] == chat else ((projects.get(projects._chats(base).get(e["of"])) or {}).get("name") or (_step(base, e["of"], None) or {}).get("short") or "another chat")
        e["says"] = f"step {found['number']}{f' of {job}' if job else ''} is done: {found['short']}" if found["number"] else f"the job {job} is finished"
    elif kind == "file":
        name = str(args.get("file") or "").strip().strip('"')
        if not name:
            raise ValueError("Which file?")
        path = Path(name).expanduser()
        e["file"] = str(path if path.is_absolute() or not folder else Path(folder) / path)
        e["says"] = f"this file is there: {e['file']}"
    elif kind == "command":
        e["command"] = str(args.get("command") or "").strip()[:2000]
        if not e["command"]:
            raise ValueError("Which command?")
        e["says"] = f"this command works: {e['command'][:120]}"
    else:
        try:
            minutes = int(args.get("in_minutes") or 0)
            clock = str(args.get("time") or "").strip()
            day = datetime.strptime(str(args["date"]).strip(), "%Y-%m-%d") if args.get("date") else now
            when = now + timedelta(minutes=minutes) if minutes > 0 else datetime.combine(day.date(), datetime.strptime(clock or "09:00", "%H:%M").time())
        except (TypeError, ValueError):
            raise ValueError("The day must look like 2027-01-31 and the time like 09:30.") from None
        if not minutes and not clock and not args.get("date"):
            raise ValueError("Until when? Fill in a day or a time.")
        if when <= now and not args.get("date"):
            when += timedelta(days=1)
        if when <= now:
            raise ValueError("That time is over already.")
        e["when"], e["says"] = when.timestamp(), f"it is {when:%a %d %b, %H:%M}"
    with _lock:
        old = [r for r in rows(base) if not (r["chat"] == chat and r["item"] == item)]
        if len(old) >= MOST:
            raise ValueError(f"{MOST} steps are waiting already.")
        _save(base, [*old, {**e, "id": max((r["id"] for r in old), default=0) + 1}])
    return e


def drop(base, chat: str, item) -> None:
    with _lock:
        old = rows(base)
        new = [r for r in old if not (r["chat"] == chat and r["item"] == item)]
        if len(new) != len(old):
            _save(base, new)


def command(base, text: str, folder: str, opt=None) -> tuple[bool, str]:
    """One command without the model, as his own shell would run it. (did it work, what it said)"""
    where = folder if folder and Path(folder).is_dir() else str(home.work(base) or Path.home())
    line = ["powershell", "-NoProfile", "-NonInteractive", "-Command", f"[Console]::OutputEncoding=[Text.Encoding]::UTF8; {text}\nif (-not $?) {{ exit 1 }}; if ($LASTEXITCODE) {{ exit $LASTEXITCODE }}"] if os.name == "nt" else ["sh", "-c", text]
    try:
        done = subprocess.Popen(line, cwd=where, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        return False, str(exc)
    try:
        out = done.communicate(timeout=LONG)[0]
    except subprocess.TimeoutExpired:
        procs.stop([done.pid])
        done.communicate()
        return False, f"it ran longer than {LONG} seconds and was stopped"
    return done.returncode == 0, out.decode("utf-8", "replace").strip()


def is_so(base, e: dict, now: float | None = None) -> tuple[bool, str]:
    """(is it so, what was seen)"""
    now = now or time.time()
    if e["kind"] == "time":
        return now >= e["when"], ""
    if e["kind"] == "file":
        found = [p for p in (glob.glob(e["file"]) or [e["file"]]) if os.path.exists(p)]
        if not found:
            return False, "not there yet"
        size = sum(os.path.getsize(p) for p in found)      # still being written: it grows between two looks
        return e.get("size") == size, f"{size} bytes"
    if e["kind"] == "command":
        ok, said = command(base, e["command"], e.get("folder") or "")
        return ok and said.strip().lower() not in ("false", "0"), said[-300:]      # PowerShell's Test-Path says False and is content with itself
    found = _step(base, e["of"], e["step"])
    if not found:
        return False, "that step is not there any more"
    return found["stands"] in GONE, "it was NOT done" if found["stands"] == "not done" else found["stands"]


def look(base, go, tell, now: float | None = None) -> list[dict]:
    """Every wait once. go(chat, why): that chat may go on. tell(chat, text): something he has to know."""
    ready = []
    for e in rows(base):
        v = plan_view.shown(base, e["chat"])
        step = next((i for i in (v or {}).get("items", []) if i["id"] == e["item"]), None)
        if v and (step and (not step["hold"] or step["stands"] not in ("waiting", "open")) or v.get("moved")):      # he let it go, or it is closed
            drop(base, e["chat"], e["item"])
            continue
        if not step:                                  # a job without steps has no picture: its place says whether it still stands there
            at = plan_view.folder(base, e["chat"])
            nodes = (plan_view.load(at.with_name(f"{at.name}.state.json"), {}).get("stack") or {}).get("nodes") or []
            if not any(n["id"] == e["item"] and n.get("hold") for n in nodes):
                drop(base, e["chat"], e["item"])
                continue
        try:
            ok, seen = is_so(base, e, now)
        except Exception as exc:                      # a fault in one never stops the others
            ok, seen = False, f"{type(exc).__name__}: {exc}"
        with _lock:
            new = rows(base)
            mine = next((r for r in new if r["id"] == e["id"]), None)
            if not mine:
                continue
            bad = seen in ("it was NOT done", "that step is not there any more") and not mine.get("told")
            mine.update(tries=mine["tries"] + 1, last=seen, looked=time.time(), told=bool(mine.get("told") or bad), **({"size": int(seen.split()[0])} if e["kind"] == "file" and seen.endswith("bytes") else {}))
            _save(base, new if not ok else [r for r in new if r is not mine])
        if bad:
            tell(e["chat"], f"This chat waits until {e['says']}. But {seen}, so it would wait forever. Press Go on in the plan, or choose something else.")
        if ok:
            stands = bool(v and v["held"] and step and step["path"]) or not step
            if step:
                plan_view.send_fix(base, e["chat"], "free", e["item"])
            if stands:                                # it is there already and waits: else it only turns green
                go(e["chat"], e["says"])
            ready.append(e)
    return ready


def targets(base, trial: bool = True) -> list[dict]:
    """What a step can wait for: every open job with its open steps."""
    out = []
    for path in (home.kept(base) / "stack").glob("*.plan.json"):
        v = plan_view.load(path, {})
        if not v.get("items") or v.get("moved") or not v.get("open"):
            continue
        chat = path.name.removesuffix(".plan.json")
        project = projects.get(projects._chats(base).get(chat))
        if not trial and project and home.is_test(base, project["root_path"]):
            continue
        out.append({"chat": chat, "what": " ".join(v["said"][0].split())[:80], "project": project["name"] if project else "", "at": v["at"],
                    "steps": [{"id": i["id"], "number": i["number"], "short": i["short"]} for i in v["items"] if i["stands"] in ("waiting", "open")]})
    return sorted(out, key=lambda t: -t["at"])[:20]


def of_chat(base, chat: str) -> dict:
    return {r["item"]: {k: r.get(k) for k in ("says", "last", "looked")} for r in rows(base) if r["chat"] == chat}


def tool(base, args: dict, chat: str, item, folder: str = "") -> str:
    """The model's side (tool timer, op wait): it stops at its step until something is so."""
    kind = next((k for k in ("file", "command") if args.get(k)), "step" if args.get("job") else "time")
    more = dict(args, kind=kind)
    if kind == "step":
        name = str(args["job"]).strip().lower()
        t = next((t for t in targets(base) if t["chat"] != chat and name in f"{t['project']} {t['what']}".lower()), None)
        if not t:
            raise ValueError("There is no open job with that name in another chat. Open ones: " + ("; ".join(x["project"] or x["what"] for x in targets(base) if x["chat"] != chat) or "none"))
        more.update(of=t["chat"], step=None)
    e = add(base, chat, item, more, folder)
    return f"WAITING until {e['says']}. The app looks every minute and brings you back to this step by itself. Now tell the user so in one line and call nothing more."


def tick(app, go, tell, every: float = 60) -> None:
    while True:
        time.sleep(every)
        try:
            if file(app.base).is_file():
                look(app.base, go, tell)
        except Exception:
            log.exception("waits")
