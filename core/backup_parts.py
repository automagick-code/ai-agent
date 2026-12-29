"""WHAT BELONGS TO A BACKUP and where it stands (core/backup.py writes it, core/restore.py and restore_start.py put it back).
Four parts, each on its own: settings (config without his chats, his job flows, the tools the agent made), chats (everything of home.kept: chats, thinking, plans, notes, timers, the list of projects), undo (copies for Undo and the app's trash), projects (the folder of real jobs).
Never: models, llama.cpp, logs, the pairing with the browser, what only belongs to this one copy of the app."""
from __future__ import annotations

import fnmatch
import os
import re
import shutil
from pathlib import Path

from . import home

PARTS = {"settings": "Settings", "chats": "Chats", "undo": "Undo copies and the app's trash", "projects": "Projects"}
REST = "_restore"                                     # where a restore lies ready until the next start
CHATS = (*home.NAMES, "chats_old", "chat_also.json", "chat_folders.json", "guard.json", "outside_sent.json", "project_tools.json", "project_uses.json", "roadmap.json", "saved_projects.json", "waits.json", "days.json", "activity.db")
UNDO = ("undo", "trash")
OWN = ("home.json", "copy.json", "backup.json", "self_update.json", "updates.json", "relaunch.json", "storage_sizes.json", "browser_line.json", "browser_extension_key", "web_cookies.txt", "shortcut_icon", "bench_inbox", "idle_tests.json", "keep_testing.json", REST, "*.tmp", "*.new", "*.bad", "*.broken-*")      # stays with this copy of the app
FLOWS = ("_workflows", "_manuals")                    # they stand in the folder for projects, but they are settings
MODELS = (".gguf", ".safetensors")
_BAD = re.compile(r'[\x00-\x1f<>:"|?*\\]|[. ]$')
_DEVICE = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)


def safe(name: str) -> bool:
    """Only names that stay inside, on Windows too."""
    parts = name.rstrip("/").split("/")
    return bool(name) and not name.startswith("/") and all(p and p not in (".", "..") and not _BAD.search(p) and not _DEVICE.fullmatch(p) for p in parts)


def fits(name: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(name.lower(), p.lower()) for p in patterns)


def places(base) -> dict:
    """The folders everything hangs on. A backup remembers them, so that paths can be turned into the new ones."""
    work = home.work(base)
    return {"app": str(Path(base)), "chats": str(home.kept(base)), "work": str(work) if work else ""}


def roots(base) -> dict[str, Path]:
    """Folder in the .zip -> folder on this PC."""
    work, kept = home.work(base), home.kept(base)
    out = {"settings/config": Path(base) / "config", "chats": kept, "undo": kept}
    return out | ({"settings/flows": work, "projects": work} if work else {})


def _names(folder: Path) -> list[str]:
    try:
        return sorted(os.listdir(folder))
    except OSError:
        return []


def tops(base, part: str) -> list[tuple[str, str]]:
    """What stands there now, highest level only: [(folder in the .zip, name)]."""
    base, kept = Path(base), home.kept(base)
    apart = os.path.normcase(kept.absolute()) != os.path.normcase((base / "config").absolute())
    if part == "settings":
        return [("settings/config", n) for n in _names(base / "config") if not fits(n, (*CHATS, *OWN))] + [("settings/flows", n) for n in FLOWS if (w := home.work(base)) and (w / n).is_dir()]
    if part == "chats":
        return [("chats", n) for n in _names(kept) if n not in UNDO and not fits(n, (REST, "*.tmp", "*.new")) and (apart or fits(n, CHATS))]
    if part == "undo":
        return [("undo", n) for n in UNDO if (kept / n).is_dir()]
    if part == "projects":
        return [("projects", n) for n in _names(home.work(base)) if n not in (*FLOWS, REST)] if home.work(base) else []
    raise ValueError("There is no such part.")


def long(path) -> str:
    """Windows ends a path at 260 characters unless it is told not to."""
    text = os.path.abspath(path)
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    return "\\\\?\\UNC" + text[1:] if text.startswith("\\\\") else "\\\\?\\" + text


def clear(folder) -> None:
    """Away with it; git marks its files read-only, and Windows does not delete such a file."""
    def again(act, path, _exc) -> None:
        try:
            os.chmod(path, 0o700)
            act(path)
        except OSError:
            pass
    shutil.rmtree(long(folder), onexc=again)


def link(path: str) -> bool:
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path)


def walk(top: str, inside: str, missed: list):
    """(path, name in the .zip, size) of every file below; an empty folder has the size -1. Links to other places are not followed."""
    if link(top):
        missed.append(f"{inside}: a link to another place")
        return
    if os.path.isfile(top):
        name = os.path.basename(top).lower()
        if name.endswith(MODELS):
            missed.append(f"{inside}: a model")
        elif not fits(name, ("symphony* 20??-??-?? ??????.zip", "symphony* 20??-??-?? ??????.zip.part")):       # no backup inside of a backup
            yield top, inside, os.path.getsize(top)
        return
    try:
        names = sorted(os.listdir(top))
    except OSError as exc:
        missed.append(f"{inside}: {exc.strerror or exc}")
        return
    if not names:
        yield top, inside, -1
    for name in names:
        if inside == "undo/undo" and name in ("store", "links") or name == "__pycache__":      # filled anew by themselves
            continue
        yield from walk(os.path.join(top, name), f"{inside}/{name}", missed)


def files(base, part: str, missed: list, only=None):
    """only: just these names of the highest level."""
    where = roots(base)
    for root, name in tops(base, part):
        if only is None or name in only:
            yield from walk(long(where[root] / name), f"{root}/{name}", missed)


def sizes(base) -> dict:
    out = {}
    for part in PARTS:
        all_ = [s for _p, _n, s in files(base, part, []) if s >= 0]
        out[part] = {"files": len(all_), "size": sum(all_)}
    return out
