"""Every file the model changes is copied first, so one click puts it all back. Nothing here needs git, and a file
that somebody changed afterwards is left alone. Kept in config/undo/<chat>/<reply>/."""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import shutil
import threading
import time
from pathlib import Path

from . import recycle

BIG, KEEP = 20_000_000, 40          # larger files are not copied; how many replies are kept in all
_lock = threading.RLock()


def _home(base: Path, chat_id: str) -> Path:
    return base / "config" / "undo" / (re.sub(r"[^\w\-]", "", str(chat_id))[:60] or "none")


def _mark(path: Path) -> str:
    """What the file holds now, as a short code. "" = it is not there."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return ""


def _write(file: Path, data) -> None:
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(file)


class Changes:
    """The files changed in one reply."""

    def __init__(self, base: Path, chat_id: str) -> None:
        self.base, self.id = base, str(time.time_ns() // 1_000_000)
        self.folder = _home(base, chat_id) / self.id
        self.files: list[dict] = []
        self.missed: list[str] = []       # changed, but could not be copied

    @contextlib.contextmanager
    def watch(self, path: Path):
        """Around one change: copy the file before it, note what it became after it."""
        known = next((f for f in self.files if f["path"] == str(path)), None)
        copy, before = None, ""
        if not known:
            try:
                if path.is_dir() or (path.is_file() and path.stat().st_size > BIG):
                    raise OSError("not copied")
                before = _mark(path)
                if before:
                    self.folder.mkdir(parents=True, exist_ok=True)
                    copy = f"{len(self.files)}-{len(self.missed)}.before"
                    shutil.copyfile(path, self.folder / copy)
            except OSError:
                yield                     # the change itself must still go on
                self.missed.append(str(path))
                return
        yield
        with _lock:
            if not known:
                known = {"path": str(path), "copy": copy, "before": before}
                self.files.append(known)
            known["after"] = _mark(path)
            self.folder.mkdir(parents=True, exist_ok=True)
            _write(self.folder / "files.json", {"id": self.id, "time": time.time(), "files": self.files})

    def event(self) -> dict | None:
        """For the chat page: what the Undo link is about."""
        if not self.files:
            return None
        return {"type": "changed", "id": self.id, "files": [f["path"] for f in self.files], "missed": self.missed}


def _load(base: Path, chat_id: str, id_: str) -> tuple[Path, dict]:
    folder = _home(base, chat_id) / re.sub(r"\D", "", str(id_))
    try:
        return folder, json.loads((folder / "files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("These changes are no longer saved, so they cannot be undone here.") from exc


def switch(base: Path, chat_id: str, id_: str, back: bool = True) -> dict:
    """back: put the files as they were before the reply. Not back: as the model left them."""
    with _lock:
        folder, data = _load(base, chat_id, id_)
        done, left = [], []
        for n, f in enumerate(data["files"]):
            path = Path(f["path"])
            if bool(f.get("undone")) == back:
                continue
            have, want, copy = (f["after"], f["before"], f.get("copy")) if back else (f["before"], f["after"], f.get("made"))
            try:
                if _mark(path) != have:
                    left.append(f"{path.name}: changed again since, so it was left alone")
                    continue
                if have == want:
                    f["undone"] = back
                    continue
                if back and have:                     # keep the model's version, so this can be taken back too
                    f["made"] = f"{n}.after"
                    shutil.copyfile(path, folder / f["made"])
                if want:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(folder / copy, path)
                else:
                    recycle.recycle(path)
                f["undone"] = back
                done.append(str(path))
            except OSError as exc:
                left.append(f"{path.name}: {exc}")
        _write(folder / "files.json", data)
        if done:
            _tell(base, chat_id, back, done)
        return {"done": done, "left": left, "undone": any(f.get("undone") for f in data["files"])}


def _tell(base: Path, chat_id: str, back: bool, files: list[str]) -> None:
    """The model is told with the next message, or it would still believe in its own version."""
    file = _home(base, chat_id) / "tell.json"
    try:
        said = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        said = []
    what = ("pressed Undo. These files are back to how they were before your changes: " if back
            else "put your changes back. These files are again as you left them: ")
    _write(file, said + ["The user " + what + ", ".join(files) + "."])


def news(base: Path, chat_id: str) -> str:
    """What the user undid since the last reply. Given once."""
    file = _home(base, chat_id) / "tell.json"
    with _lock:
        try:
            said = json.loads(file.read_text(encoding="utf-8"))
            _write(file, [])
        except (OSError, ValueError):
            return ""
    return "[check] This is an automatic note from the app. " + " ".join(said) + " Read them again before you rely on them." if said else ""


def tidy(base: Path) -> None:
    """Keep the newest replies only."""
    top = base / "config" / "undo"
    if not top.is_dir():
        return
    sets = sorted((p for chat in top.iterdir() if chat.is_dir() for p in chat.iterdir() if p.is_dir()), key=lambda p: p.name)
    for old in sets[:-KEEP]:
        shutil.rmtree(old, ignore_errors=True)
