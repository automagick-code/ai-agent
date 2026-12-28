"""Every file the model changes is copied first, so one click puts it all back. Nothing here needs git, and a file
that somebody changed afterwards is left alone. Kept in config/undo/<chat>/<reply>/."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from . import recycle, trash  # noqa: F401  (recycle: the Windows bin, see agent_tools)
from . import home

BIG = 100_000_000          # larger files are not read or copied here
_lock = threading.RLock()


def _home(base: Path, chat_id: str) -> Path:
    return home.kept(base) / "undo" / (re.sub(r"[^\w\-]", "", str(chat_id))[:60] or "none")


def _mark(path: Path) -> str:
    """What the file holds now, as a short code. "" = it is not there."""
    try:
        if path.is_dir():
            return "folder"
        if path.stat().st_size > BIG:              # reading it all would take too long
            return f"size {path.stat().st_size}"
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return ""


def _write(file: Path, data) -> None:
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(file)


class Changes:
    """The files changed in one reply. A checkpoint starts a new part, so the model can go back to it."""

    def __init__(self, base: Path, chat_id: str) -> None:
        self.base, self.chat_id, self.parts = base, chat_id, []
        self.missed: list[str] = []       # changed, but could not be copied
        self.opt = lambda _id: True       # his switches "Undo for changed files" and "Undo for deleted files"; the Runner puts the real ones here
        self._start()

    def _start(self, name: str = "") -> None:
        self.id = str(max(time.time_ns() // 1_000_000, int(self.parts[-1]) + 1 if self.parts else 0))
        self.parts.append(self.id)
        self.folder = _home(self.base, self.chat_id) / self.id
        self.files: list[dict] = []
        self.name, self.what = name, ""

    def step(self, what: str) -> None:
        """One tool call is about to change files: it can be undone on its own."""
        if self.files:
            self.shown = self._all()
            self._start()
        self.what = " ".join(str(what).split())[:160]

    def checkpoint(self, name: str = "") -> str:
        """Everything from here on can be undone on its own."""
        self.shown = self._all()
        self._start(name)
        self.close()
        return self.id

    shown: list = []

    def _all(self) -> list[str]:
        return list(dict.fromkeys([*self.shown, *(f["path"] for f in self.files)]))

    def _find(self, path: Path) -> dict | None:
        return next((f for f in self.files if f["path"] == str(path)), None)

    def close(self) -> None:
        """Write it down."""
        with _lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            _write(self.folder / "files.json", {"id": self.id, "time": time.time(), "name": self.name, "what": self.what, "files": self.files})

    @contextlib.contextmanager
    def watch(self, path: Path):
        """Around one change: copy the file before it, note what it became after it."""
        if self.opt("keep.change") is False:
            yield
            return
        known = self._find(path)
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
            self.close()

    # what a command did (see watch.py); these return False when it cannot be undone
    def created(self, path: Path) -> bool:
        if self.opt("keep.change") is False:
            return False
        known = self._find(path)
        if known:
            known["after"] = _mark(path)
        else:
            self.files.append({"path": str(path), "copy": None, "before": "", "after": _mark(path)})
        return True

    def replaced(self, path: Path, copy: Path) -> bool:
        if self.opt("keep.change") is False:
            return False
        known = self._find(path)
        if not known:
            name = f"{len(self.files)}-c.before"
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                before = _mark(copy)
                os.replace(copy, self.folder / name)
            except OSError:
                return False
            known = {"path": str(path), "copy": name, "before": before}
            self.files.append(known)
        known["after"] = _mark(path)
        return True

    def deleted(self, path: Path, copy: Path | None = None, at: Path | None = None) -> bool:
        """copy: a copy that goes to the trash now. at: where the deleted thing already is."""
        if self.opt("keep.gone") is False:
            return False
        known = self._find(path)
        try:
            at = at or trash.put(self.base, path, copy)
        except OSError:
            return bool(known)
        if not known:
            known = {"path": str(path), "copy": str(at), "before": _mark(at)}
            self.files.append(known)
        known["after"] = ""
        return True

    def moved(self, path: Path, to: Path) -> None:
        """A file went to another place (core/video/sorting.py): undo moves it back, nothing is copied. Call close() after the last one."""
        self.files.append({"path": str(path), "copy": str(to), "before": _mark(to), "after": "", "moved": True})

    def event(self) -> dict | None:
        """For the chat page: what the Undo link is about."""
        files = self._all()
        if not files:
            return None
        return {"type": "changed", "id": "-".join(self.parts), "files": files, "missed": self.missed}


def _load(base: Path, chat_id: str, id_: str) -> tuple[Path, dict]:
    folder = _home(base, chat_id) / re.sub(r"\D", "", str(id_))
    try:
        return folder, json.loads((folder / "files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("These changes are no longer saved, so they cannot be undone here.") from exc


def switch(base: Path, chat_id: str, id_: str, back: bool = True, tell: bool = True, only: str = "") -> dict:
    """back: put the files as they were before the reply. Not back: as the model left them.
    A reply has a part for each step: "1-2-3", undone from the last to the first. only: just this file."""
    with _lock:
        parts = [x for x in str(id_).split("-") if x]
        done, left, undone = [], [], False
        for part in (reversed(parts) if back else parts):
            one = _switch(base, chat_id, part, back, len(parts) > 1, only)
            done, left, undone = done + one["done"], left + one["left"], undone or one["undone"]
        done = list(dict.fromkeys(done))
        if done and tell:
            _tell(base, chat_id, back, done)
        return {"done": done, "left": left, "undone": undone}


def _switch(base: Path, chat_id: str, id_: str, back: bool, gone_is_fine: bool = False, only: str = "") -> dict:
    try:
        folder, data = _load(base, chat_id, id_)
    except ValueError:
        if gone_is_fine:
            return {"done": [], "left": [], "undone": False}
        raise
    done, left = [], []
    rows = list(enumerate(data["files"]))
    for n, f in (reversed(rows) if back else rows):
        path = Path(f["path"])
        if bool(f.get("undone")) == back or (only and f["path"] != only):
            continue
        have, want, copy = (f["after"], f["before"], f.get("copy")) if back else (f["before"], f["after"], f.get("made"))
        try:
            if _mark(path) != have:
                left.append(f"{path.name}: changed again since, so it was left alone")
                continue
            if have == want:
                f["undone"] = back
                continue
            if back and have and want:            # keep the model's version, so this can be taken back too
                f["made"] = f"{n}.after"
                shutil.copyfile(path, folder / f["made"])
            if want:
                source = folder / copy            # a full path (in the trash) stays itself
                if f.get("moved") and _mark(source) != f["before"]:
                    left.append(f"{path.name}: it is not at {source} any more, or was changed there")
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                if source.is_dir() or f.get("moved") or (Path(copy).is_absolute() and source.stat().st_size > BIG):
                    shutil.move(str(source), str(path))          # back as a whole; nothing is copied
                    trash.drop(base, str(source))
                else:
                    shutil.copyfile(source, path)
            elif f.get("moved"):                  # not back: once more to its new place
                if Path(f["copy"]).exists():
                    raise OSError(f"there is something at {f['copy']} already")
                Path(f["copy"]).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), f["copy"])
            else:
                at = trash.put(base, path)
                f["copy" if not back else "made"] = str(at)
            f["undone"] = back
            done.append(str(path))
        except OSError as exc:
            left.append(f"{path.name}: {exc}")
    _write(folder / "files.json", data)
    return {"done": done, "left": left, "undone": any(f.get("undone") for f in data["files"])}


def sets(base: Path, chat_id: str) -> list[dict]:
    """The saved parts of this chat, newest first."""
    out = []
    home = _home(base, chat_id)
    for folder in sorted((p for p in home.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True) if home.is_dir() else []:
        try:
            data = json.loads((folder / "files.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"id": folder.name, "time": data.get("time"), "name": data.get("name", ""), "what": data.get("what", ""),
                    "files": [f["path"] for f in data["files"] if not f.get("undone")]})
    return out


def say(base: Path, chat_id: str, text: str) -> None:
    """The model is told with the next message."""
    file = _home(base, chat_id) / "tell.json"
    with _lock:
        try:
            said = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            said = []
        file.parent.mkdir(parents=True, exist_ok=True)
        _write(file, said + [text])


def _tell(base: Path, chat_id: str, back: bool, files: list[str]) -> None:
    """Without this it would still believe in its own version."""
    what = ("pressed Undo. These files are back to how they were before your changes: " if back
            else "put your changes back. These files are again as you left them: ")
    say(base, chat_id, "The user " + what + ", ".join(files) + ". Read them again before you rely on them.")


def news(base: Path, chat_id: str) -> str:
    """What happened since the last reply (undo, the user's list). Given once."""
    file = _home(base, chat_id) / "tell.json"
    with _lock:
        try:
            said = json.loads(file.read_text(encoding="utf-8"))
            _write(file, [])
        except (OSError, ValueError):
            return ""
    return "[check] This is an automatic note from the app. " + " ".join(said) if said else ""


def tidy(base: Path, opt=None) -> None:
    """Removes what is older than the Tools page says, then the oldest while there is too much."""
    from .options import Options
    opt = opt or Options({})
    days, most, free = float(opt("keep.days")), float(opt("keep.gb")) * 1e9, float(opt("keep.free")) * 1e9
    trash.tidy(base, days, most, free)
    top = home.kept(base) / "undo"
    if not top.is_dir():
        return
    old = sorted((p for chat in top.iterdir() if chat.is_dir() and chat.name not in ("store", "links") for p in chat.iterdir() if p.is_dir()),
                 key=lambda p: p.name)
    limit = (time.time() - days * 86400) * 1000
    for folder in old:
        if folder.name.isdigit() and int(folder.name) < limit:
            shutil.rmtree(folder, ignore_errors=True)
    for store in (top / "store").glob("*/list.json") if (top / "store").is_dir() else ():      # a folder not worked in any more
        if store.exists() and store.stat().st_mtime * 1000 < limit:
            shutil.rmtree(store.parent, ignore_errors=True)
    for link in (top / "links").glob("*") if (top / "links").is_dir() else ():       # left by a crash
        try:
            if time.time() - link.stat().st_ctime > 86400:
                link.unlink(missing_ok=True)
        except OSError:                     # the file is open somewhere
            continue
