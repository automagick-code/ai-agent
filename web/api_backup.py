"""Page General, block Backup: making one, looking into one, putting it back at the next start, and the clock that makes one by itself (core/backup.py, core/restore.py)."""
from __future__ import annotations

import logging
import threading
import time

from core import backup, backup_parts, options, restore, timers

log = logging.getLogger("web")
EVERY, AGAIN, DAY = 60, 3600, 86400                   # seconds between two looks at the clock; after one that failed; a day
_now = {"on": False, "text": "", "done": 0, "of": 0, "stop": False, "kind": ""}
_one = threading.Lock()


def _say(text: str, done: int, of: int) -> None:
    _now.update(text=text, done=done, of=of)


def _run(app, kind: str, work) -> None:
    """One at a time. What came out stands in config/backup.json, so the page also shows it later."""
    box = backup.store(app.base)
    try:
        box.update(**{"wrong": "", "said": "", **(work() or {})})
    except backup.Stopped as exc:
        box.update(said=str(exc), wrong="")
    except Exception as exc:
        if not isinstance(exc, ValueError):
            log.exception("backup")
        box.update(wrong=str(exc)[:500] or type(exc).__name__, said="")
    finally:
        _now.update(on=False, text="", done=0, of=0, stop=False, kind="")


def _begin(app, kind: str, work, wait: bool = False) -> None:
    with _one:
        if _now["on"]:
            raise ValueError("A backup is being worked on already. Wait for it, or stop it.")
        _now.update(on=True, text="Starting", done=0, of=0, stop=False, kind=kind)
    if wait:
        return _run(app, kind, work)
    threading.Thread(target=_run, args=(app, kind, work), daemon=True).start()


def _make(app, folder, parts, kind: str):
    def work() -> dict:
        got = backup.make(app.base, folder, parts, kind, say=_say, stop=lambda: _now["stop"])
        left = f" Left out: {len(got['missed'])} ({'; '.join(got['missed'][:3])})." if got["missed"] else ""
        return {**({"last": time.time()} if {"settings", "chats"} <= set(parts) else {}), "file": got["file"], "said": f"Done and checked: {got['file']} ({got['files']} files, {max(1, round(got['size'] / 1e6))} MB).{left}"}
    return work


def view(app, req):
    d, plan = backup.store(app.base).load(), restore.plan(app.base)
    return {**d, "now": dict(_now), "waits": {k: plan.get(k) for k in ("made", "parts", "safety")} if plan.get("state") == "waits" else None, "names": backup_parts.PARTS}


def sizes(app, req):
    return {"sizes": backup_parts.sizes(app.base)}


def post(app, req):
    """{folder}, {make: [parts]}, {look: file}, {restore: file, parts}, {cancel: true} or {stop: true}."""
    b, box = req["body"], backup.store(app.base)
    parts = [p for key in ("make", "parts") for p in (b[key] if isinstance(b.get(key), list) else []) if p in backup_parts.PARTS]
    if "folder" in b:
        box.update(folder=str(backup.good_folder(app.base, b["folder"])), wrong="")
    elif "make" in b:
        folder = backup.good_folder(app.base, box.load()["folder"])
        if not parts:
            raise ValueError("Tick at least one part.")
        _begin(app, "make", _make(app, folder, parts, "backup"))
    elif "look" in b:
        return {**view(app, req), "found": restore.look(app.base, b["look"])}
    elif "restore" in b:
        file, folder = str(b["restore"]), box.load()["folder"]
        _begin(app, "restore", lambda: restore.prepare(app.base, file, parts, folder, _say, lambda: _now["stop"]) and {})
    elif b.get("cancel") is True:
        restore.cancel(app.base)
        box.update(said="It will not be put back. Nothing was changed.", wrong="")
    elif b.get("stop") is True:
        _now["stop"] = True
    return view(app, req)


def tick(app) -> None:
    opt, box, now = options.Options(app.settings.load()), backup.store(app.base), time.time()
    d = box.load()
    if not opt("backup.auto") or not d["folder"] or _now["on"] or now < d["last"] + float(opt("backup.days")) * DAY or now < d["tried"] + AGAIN:
        return
    from . import api, api_speed
    try:
        api_speed.refuse_while_busy(app)              # not into a measurement
    except (api.ApiError, ValueError):
        return
    box.update(tried=now)

    def work() -> dict:
        folder = backup.good_folder(app.base, d["folder"])
        out = _make(app, folder, ["settings", "chats", *(["projects"] if opt("backup.projects") else [])], "auto backup")()
        backup.tidy(app.base, folder, int(opt("backup.keep")))
        return out
    _begin(app, "make", work, wait=True)
    if (wrong := box.load()["wrong"]) and not d["wrong"]:      # told once, not every hour
        timers.toast("The backup did not work", wrong)


def loop(app) -> None:
    while True:
        time.sleep(EVERY)
        try:
            tick(app)
        except Exception:
            log.exception("backup by itself")


ROUTES = {("GET", "/api/backup"): view, ("POST", "/api/backup"): post, ("GET", "/api/backup/sizes"): sizes}
