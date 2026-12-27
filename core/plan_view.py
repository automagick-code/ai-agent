"""The files behind the Plan panel: the picture of a chat's steps (core/stack_view.py draws it), and his clicks on their way back into the work.
The worker's side (core/stack_chat.py) writes the picture after everything that happened and takes up the clicks before each turn. The page reads shown() and writes send_fix() (web/api_plan.py).
config/stack/<chat>.plan.json = the last picture, config/stack/<chat>.clicks.json = clicks nobody has taken up yet."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from . import home, stack_view

QUIET = 15 * 60              # says "running", but nothing was written for so long: it was cut off
_lock = threading.RLock()


# ---------- files ----------
def folder(base, chat: str) -> Path:
    """config/stack/<chat>: what belongs to this chat. The files beside it have the same name."""
    return home.kept(base) / "stack" / (re.sub(r"[^A-Za-z0-9_-]", "_", str(chat))[:80] or "_")


def place(base, chat: str) -> Path:
    at = folder(base, chat)
    return at.with_name(f"{at.name}.plan.json")


def fix_place(base, chat: str) -> Path:
    at = folder(base, chat)
    return at.with_name(f"{at.name}.clicks.json")


def save(path, data) -> None:
    path = Path(path)
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        for n in range(5):
            try:
                return os.replace(tmp, path)
            except PermissionError:                           # Windows: another program has it open for a moment
                if n == 4:
                    raise
                time.sleep(0.05)


def load(path, default=None):
    with _lock:
        try:
            got = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default
    return got if default is None or isinstance(got, type(default)) else default


# ---------- the page's side ----------
def shown(base, chat: str) -> dict | None:
    """The picture with his waiting clicks already in it. None = this chat has no steps."""
    with _lock:
        v, fixes = load(place(base, chat), {}), load(fix_place(base, chat), [])
    if not v.get("items"):
        return None
    v["running"] = v["running"] and time.time() - v["at"] < QUIET
    return stack_view.shown(v, fixes)


def send_fix(base, chat: str, do: str, item=None, what: str = "", to=None, where: str = "", more: dict | None = None) -> dict:
    """One click of his. Waits in its file until the worker's side takes it up."""
    what = str(what or "").strip()
    if do not in stack_view.DOES:
        raise ValueError("That can not be done with a step.")
    if do == "add" and not what:
        raise ValueError("Write what is to be done.")
    if len(what) > 2000:
        raise ValueError("That is too long for one step.")
    with _lock:
        v = shown(base, chat)
        if v is None:
            raise ValueError("This chat has no steps yet.")
        save(fix_place(base, chat), [*load(fix_place(base, chat), []), stack_view.move(v, item, to, where) if do == "move" else stack_view.change(v, item, what, str((more or {}).get("done") or ""), str((more or {}).get("kind") or "")) if do == "edit" else stack_view.fix(v, do, item, what)])
        return shown(base, chat)
