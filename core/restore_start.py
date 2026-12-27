"""PUTTING A BACKUP BACK, second half: at the start of the app, before anything of his is opened (main.py). Only renaming: what is there now goes to _restore/old-..., what lies ready takes its place. All or nothing: every move is written down before the first one, so also after a power cut the next start puts everything back.
If the app does not come up with what was put back, the next start takes it back too (confirm says that it came up). What was there before lies in _restore/old-... for DAYS days, beside the safety backup."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import backup, backup_parts, home, restore, timers, tool_cards_copy

log = logging.getLogger(__name__)
DAYS, TRIES = 3, 12
long = backup_parts.long


def waits(base) -> bool:
    return bool(restore.plan(base))


def _move(a, b) -> None:
    os.makedirs(os.path.dirname(long(b)), exist_ok=True)
    for n in range(TRIES):                            # a virus scanner or a window of the Explorer holds it for a moment
        try:
            return os.rename(long(a), long(b))
        except PermissionError:
            if n == TRIES - 1:
                raise
            time.sleep(.15 * (n + 1))


def _quiet(stage: Path) -> None:
    """Old timers must not all ring at once, and nothing that waited then goes on by itself now."""
    file, now = stage / "timers.json", datetime.now()
    if file.is_file():
        data = json.loads(file.read_text(encoding="utf-8-sig"))
        for e in data.get("rows") or []:
            if e.get("on", True) and e.get("next", 0) <= now.timestamp():
                try:
                    if e.get("kind") != "again":
                        raise ValueError("its time is over")
                    e["next"] = timers.upcoming(e, now).timestamp()
                except (ValueError, KeyError, StopIteration, TypeError):
                    e["on"] = False
        for n in data.get("news") or []:
            n.pop("go", None)
        file.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if (stage / "waits.json").is_file():
        (stage / "waits.json").write_text("[]", encoding="utf-8")


def _cards(base, stage: dict, parts: list) -> None:
    """The tools the agent made belong to the settings, their cards stand in the database of the chats: see tool_cards_copy.py."""
    if "settings" in parts and "chats" in parts:
        return
    now = home.kept(base) / "memory.db"
    if "settings" in parts:
        source = Path(stage["cards"]) / tool_cards_copy.NAME
        if not source.is_file():
            return
        target = source.with_name("memory.db")
        target.unlink(missing_ok=True)
        if now.is_file():
            backup.database(str(now.absolute()), target)
            _tables(target, source)
            tool_cards_copy.merge(target, source, Path(stage["settings/config"]) / "tools")
        else:
            shutil.copyfile(source, target)
    elif "chats" in parts and now.is_file() and (target := Path(stage["chats"]) / "memory.db").is_file():
        tool_cards_copy.merge(target, now, Path(base) / "config" / "tools")


def _tables(target: Path, source: Path) -> None:
    with closing(sqlite3.connect(source)) as s, closing(sqlite3.connect(target)) as c, c:
        for name in tool_cards_copy.TABLES:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone():
                c.execute(s.execute("SELECT sql FROM sqlite_master WHERE name=?", (name,)).fetchone()[0])


def _stamp(base) -> str:
    """A folder of its own for what is there now."""
    at = time.time()
    while any((restore.beside(base, r) / f"{restore.OLD}-{(name := time.strftime('%Y%m%d-%H%M%S', time.localtime(at)))}").exists() for r in backup_parts.roots(base)):
        at += 1
    return name


def _moves(base, plan: dict, stamp: str) -> list:
    """[[what: old or new, from, to]]. Projects that are not in the backup stay where they are."""
    roots, out = backup_parts.roots(base), []
    for root, folder in plan["stage"].items():
        coming = sorted(os.listdir(folder)) if Path(folder).is_dir() else []
        if root == "cards":
            if "memory.db" not in coming:
                continue
            going, coming, where, root = [("chats", n) for n in sorted(os.listdir(home.kept(base))) if n.startswith("memory.db")], ["memory.db"], home.kept(base), "chats"
        else:
            where, low = roots[root], {n.lower() for n in coming}
            going = [(r, n) for r, n in backup_parts.tops(base, root.split("/")[0]) if r == root and (root != "projects" or n.lower() in low)]
        away = restore.beside(base, root) / f"{restore.OLD}-{stamp}" / root.replace("/", "_")
        out += [["old", str(where / n), str(away / n)] for _r, n in going] + [["new", str(Path(folder) / n), str(where / n)] for n in coming]
    return out


def _back(plan: dict) -> None:
    """Everything as before, also when only half of the moves were done."""
    for what, a, b in reversed(plan["moves"]):
        a_there, b_there = os.path.lexists(long(a)), os.path.lexists(long(b))
        if what == "new" and b_there and not a_there:
            _move(b, a)
        elif what == "old" and b_there:
            if a_there:                               # the app that did not come up made a new one
                _move(a, f"{b}.{int(time.time())}.new")
            _move(b, a)


def at_start(base) -> str:
    """Called while nothing of the app runs. What was done, for the log."""
    base, plan = Path(base), restore.plan(base)
    if not plan:
        sweep(base)
        return ""
    if plan.get("state") != "waits":
        why = "The app did not come up with what was put back" if plan["state"] == "trial" else "Putting it back was interrupted"
        return _fail(base, plan, f"{why}, so everything is as it was before.")
    try:
        if "chats" in plan["parts"]:
            _quiet(Path(plan["stage"]["chats"]))
        _cards(base, plan["stage"], plan["parts"])
        plan["moves"], plan["state"] = _moves(base, plan, _stamp(base)), "doing"
        restore.keep(base, plan)
        for what, a, b in plan["moves"]:
            if what == "new" and os.path.lexists(long(b)):
                raise OSError(f"{b} is there already")
            _move(a, b)
        restore.keep(base, {**plan, "state": "trial"})
        home._seen.clear()
        return f"put back from {plan['file']}: {', '.join(plan['parts'])}"
    except Exception as exc:
        log.exception("the backup was not put back")
        return _fail(base, plan, f"The backup could not be put back, everything is as it was before. {str(exc)[:300]}")


def _fail(base, plan: dict, said: str) -> str:
    _back(plan)                                       # does this fail, the plan stays and the next start tries again
    restore.plan_file(base).unlink(missing_ok=True)
    restore.drop(base)
    home._seen.clear()
    backup.store(base).update(wrong=said, said="")
    return said


def confirm(base) -> None:
    """The app is up with what was put back."""
    plan = restore.plan(base)
    if plan.get("state") != "trial":
        return
    restore.plan_file(base).unlink(missing_ok=True)
    restore.drop(base)
    names = ", ".join(backup_parts.PARTS[p] for p in plan["parts"])
    backup.store(base).update(wrong="", said=f"Back again from the backup of {plan['made']}: {names}.", restored={"at": time.time(), "parts": plan["parts"], "made": plan["made"], "safety": plan["safety"], "locked": plan["locked"]})


def failed(base) -> bool:
    """The app ended while it came up with what was put back: one more start brings the old state."""
    return restore.plan(base).get("state") == "trial"


def sweep(base) -> None:
    """What was there before a restore, after DAYS days."""
    for folder in {restore.beside(base, r) for r in backup_parts.roots(base)}:
        for old in folder.glob(f"{restore.OLD}-*") if folder.is_dir() else ():
            hit = re.fullmatch(r"old-(\d{8}-\d{6})", old.name)
            if hit and time.mktime(time.strptime(hit[1], "%Y%m%d-%H%M%S")) < time.time() - DAYS * 86400:
                backup_parts.clear(old)
