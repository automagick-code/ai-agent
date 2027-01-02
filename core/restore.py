"""PUTTING A BACKUP BACK, first half (the app runs): look inside, make a safety backup of what is there now, unpack beside the real folders, look it over, turn old paths into new ones. Nothing of his is touched here. The second half is restore_start.py: at the next start, before anything is opened, the folders are swapped.
Where it waits: _restore in config and in the folder of his chats (on the same drive, so that the swap is only renaming); _restore/plan.json in config says what is to be done."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import time
import zipfile
from contextlib import closing
from pathlib import Path

from . import backup, backup_parts, home, tool_cards_copy
from .moved_paths import Moved
from .restore_look import look, open_, root_of  # noqa: F401  (look: for the page)

NEW, OLD = "new", "old"


def plan_file(base) -> Path:
    return Path(base) / "config" / backup_parts.REST / "plan.json"


def plan(base) -> dict:
    try:
        return json.loads(plan_file(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def keep(base, data: dict) -> None:
    file = plan_file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())                          # it must stand there before a folder moves
    os.replace(temp, file)


def beside(base, root: str) -> Path:
    """The folder _restore for this part: on the drive of the real one, not among his projects when it can stand elsewhere."""
    where, kept = backup_parts.roots(base)[root], home.kept(base)
    if root in ("projects", "settings/flows") and kept.is_dir() and where.is_dir() and os.stat(kept).st_dev == os.stat(where).st_dev:
        where = kept
    return where / backup_parts.REST


def _unpack(z, told: dict, parts: list, stage: dict, say, stop) -> None:
    rows, seen, count = [], set(), {p: [0, 0] for p in parts}
    for item in z.infolist():
        name = item.filename
        if name.split("/")[0] not in parts:
            continue
        if not backup_parts.safe(name) or name.rstrip("/").lower() in seen:
            raise ValueError(f"There is a file in it that does not belong there: {name[:100]}")
        seen.add(name.rstrip("/").lower())
        root, rest = root_of(name)
        if name == f"settings/{tool_cards_copy.NAME}":
            root, rest = "cards", tool_cards_copy.NAME
        if not root or root not in stage:
            raise ValueError(f"There is a file in it that does not belong there: {name[:100]}")
        if root == "settings/config" and backup_parts.fits(rest.split("/")[0], backup_parts.OWN):
            raise ValueError(f"There is a file in it that does not belong there: {name[:100]}")
        rows.append((item, root, rest))
    need = {}
    for item, root, _rest in rows:
        drive = os.stat(stage[root].parents[1]).st_dev
        need[drive] = need.get(drive, 0) + item.file_size
    for root in {r for _i, r, _n in rows}:
        folder = stage[root].parents[1]
        if shutil.disk_usage(folder).free < need[os.stat(folder).st_dev] * 1.05:
            raise ValueError(f"There is not enough room on the drive of {folder}.")
    for n, (item, root, rest) in enumerate(rows):
        if n % 20 == 0:
            say(f"Unpacking {rest[-80:]}", n, len(rows))
            if stop():
                raise backup.Stopped("Stopped. Nothing was changed.")
        to = Path(backup_parts.long(stage[root] / rest))
        if item.is_dir():
            to.mkdir(parents=True, exist_ok=True)
            continue
        to.parent.mkdir(parents=True, exist_ok=True)
        with z.open(item) as a, open(to, "wb") as b:  # reading to the end also compares the checksum
            shutil.copyfileobj(a, b, 1 << 20)
        try:
            when = time.mktime((*item.date_time, 0, 0, -1))
            os.utime(to, (when, when))
        except (OSError, OverflowError, ValueError):
            pass
        part = item.filename.split("/")[0]
        count[part][0] += 1
        count[part][1] += item.file_size
    for part in parts:
        if count[part] != [told["parts"][part]["files"], told["parts"][part]["size"]]:
            raise ValueError(f"The backup is not whole: {backup_parts.PARTS[part]} has {count[part][0]} files, it should have {told['parts'][part]['files']}.")


def _settle(told: dict, stage: dict, base) -> None:
    """Old places become new ones, and what would stop the app from starting is found now."""
    moved = Moved(told["places"], backup_parts.places(base))
    if moved.any:
        for root in ("settings/config", "chats", "cards"):
            if root in stage and stage[root].is_dir():
                moved.folder(stage[root])
        if "undo" in stage:                           # the copies themselves are his files: only the lists
            for file in [*stage["undo"].glob("undo/*/*/files.json"), *stage["undo"].glob("trash/index.json")]:
                moved.file(file)
    settings = stage.get("settings/config", Path("-")) / "settings.json"
    if settings.is_file():
        data = json.loads(settings.read_text(encoding="utf-8"))
        for key, there in (("models_dir", os.path.isdir), ("llama_dir", os.path.isdir), ("server_path", os.path.isfile)):
            if data.get(key) and not there(data[key]):
                data[key] = ""                        # another PC: the app looks for them itself
        settings.write_text(json.dumps(data, indent=2), encoding="utf-8")
    for file in [*stage.get("chats", Path("-")).glob("*.db"), *stage.get("cards", Path("-")).glob("*.db")]:
        with closing(sqlite3.connect(file)) as c:
            if c.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError(f"The database {file.name} in the backup is broken.")


def drop(base, folder: str = NEW) -> None:
    """What lies ready goes; nothing of his is in it."""
    for root in backup_parts.roots(base):
        backup_parts.clear(beside(base, root) / folder)


def cancel(base) -> None:
    if plan(base).get("state") == "waits":
        plan_file(base).unlink(missing_ok=True)
        drop(base)


def prepare(base, file, parts, folder="", say=lambda *_: None, stop=lambda: False) -> dict:
    """folder: his folder for backups; the safety backup goes there, else beside the file, else into the app's folder."""
    base = Path(base)
    z, told = open_(file)
    with z:
        parts = [p for p in backup_parts.PARTS if p in parts and p in told["parts"]]
        if not parts:
            raise ValueError("Tick at least one part.")
        if "projects" in parts and not home.work(base):
            raise ValueError("There is no folder for projects here yet.")
        cancel(base)
        drop(base)
        only = {root_of(n)[1].split("/")[0] for n in z.namelist() if n.startswith("projects/")}
        safety = _safety(base, [p for p in parts if any(backup_parts.tops(base, p))], [folder, Path(str(file).strip().strip('"')).parent, base / "backups"], only, say, stop)
        stage = {r: beside(base, r) / NEW / r.replace("/", "_") for r in backup_parts.roots(base) if r.split("/")[0] in parts}
        if "settings" in parts:
            stage["cards"] = beside(base, "chats") / NEW / "cards"
        try:
            for path in stage.values():
                path.parents[1].mkdir(parents=True, exist_ok=True)
            _unpack(z, told, parts, stage, say, stop)
            say("Looking it over", 0, 0)
            _settle(told, stage, base)
        except (OSError, zipfile.BadZipFile, sqlite3.Error, EOFError, NotImplementedError, RuntimeError, ValueError) as exc:
            drop(base)
            if isinstance(exc, backup.Stopped):
                raise
            raise ValueError(f"Nothing was changed. {exc}") from exc
    data = {"state": "waits", "parts": parts, "file": str(file), "made": told.get("made", ""), "locked": told.get("who") != backup.who(), "safety": safety, "stage": {r: str(p) for r, p in stage.items()}, "at": time.time(), "moves": []}
    keep(base, data)
    return data


def _safety(base, parts, folders, only, say, stop) -> str:
    """No restore without it."""
    if not parts:
        return ""
    said = ""
    for folder in folders:
        try:
            if folder == base / "backups":
                folder.mkdir(exist_ok=True)
            if not str(folder).strip() or not Path(folder).is_dir():
                continue
            return backup.make(base, folder, parts, "before restore", only, lambda t, a, b: say(f"First a safety backup. {t}", a, b), stop)["file"]
        except backup.Stopped:
            raise
        except ValueError as exc:
            said = str(exc)
    raise ValueError(f"Nothing was changed, because the safety backup of what is there now did not work. {said}")
