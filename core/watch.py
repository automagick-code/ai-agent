"""What did a command do to the files? The app looks before and after it, so that Undo works for commands and scripts too,
and the model is told what its command really did.

A copy of every watched file waits in config/undo/store; only files that changed since last time are copied again.
Files above the copy limit get a second name for the same data (a hard link) while the command runs: that costs no space
and saves them from being deleted, but not from being overwritten."""
from __future__ import annotations

import filecmp
import fnmatch
import hashlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from . import checks, kinds, places, textfile, trash
from . import home as own_home

SECONDS = 25                 # looking takes longer than this: the folder is too big to watch
MOST_NEW = 3000
_lock = threading.RLock()


def _mark(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8", "replace")).hexdigest()[:20]


def scan(area: Path, skip: set[str], leave: set[Path], most: int) -> dict[str, tuple[int, int]] | None:
    """path -> (size, changed). None = too big to watch."""
    out: dict[str, tuple[int, int]] = {}
    started, todo = time.monotonic(), [str(area)]
    leave_out = {str(x) for x in leave}
    if area.is_file():
        stat = area.stat()
        return {str(area): (stat.st_size, stat.st_mtime_ns)}
    while todo:
        try:
            with os.scandir(todo.pop()) as inner:
                for x in inner:
                    if x.path in leave_out or x.is_symlink():
                        continue
                    if x.is_dir(follow_symlinks=False):
                        if x.name not in skip:
                            todo.append(x.path)
                    elif x.is_file(follow_symlinks=False):
                        stat = x.stat(follow_symlinks=False)
                        out[x.path] = (stat.st_size, stat.st_mtime_ns)
        except OSError:
            continue
        if len(out) > most or time.monotonic() - started > SECONDS:
            return None
    return out


def areas(access, command: str, cwd: Path) -> list[Path]:
    """Which folders to look at: the opened folder the command runs in, and the places it names."""
    found = [next((r for r in access.roots if cwd == r or r in cwd.parents), cwd)]
    _acts, touched = kinds.look(command, cwd)
    for name, way, _line in touched:
        path = Path(name.split("*")[0].split("?")[0]).expanduser()
        path = path if path.exists() else path.parent
        root = next((r for r in access.roots if path == r or r in path.parents), None)
        if root:
            found.append(root)
        elif way != "read" and path.exists() and not access.own(path):
            found.append(path)
    home, out = Path.home(), []
    for path in found:
        big = path == Path(path.anchor) or path == home or path in home.parents or places.system(path) in ("windows", "programs")
        if not big and not any(path == o or o in path.parents for o in out):
            out = [o for o in out if path not in o.parents] + [path]
    return out[:6]


MODELS = (".gguf", ".safetensors", ".ckpt", ".pt", ".pth", ".onnx", ".vhdx", ".iso")      # never copied (his word 01-01 11:49); deleted ones can still be put back, by a second name for the same file


class Watch:
    """Around one command."""

    def __init__(self, access, command: str, cwd: Path) -> None:
        self.access, self.opt, self.base = access, access.opt, access.base
        self.skip = set(self.opt.lines("keep.skip"))
        self.quiet = re.compile("|".join(fnmatch.translate(x) for x in self.opt.lines("keep.quiet")) or r"(?!)", re.I)
        self.places = areas(access, command, cwd)
        self.before: dict[Path, dict] = {}
        self.unwatched: list[Path] = []
        self.links: dict[str, Path] = {}

    def _store(self, area: Path) -> Path:
        return own_home.kept(self.base) / "undo" / "store" / _mark(str(area))

    def _leave(self, area: Path) -> set[Path]:
        return textfile.own(self.access, area) | {self.access.protected, own_home.kept(self.base)}

    def _known(self, area: Path) -> dict:
        try:
            return json.loads((self._store(area) / "list.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def start(self) -> None:
        """Look, and bring the copies up to date."""
        with _lock:
            for area in self.places:
                seen = scan(area, self.skip, self._leave(area), int(self.opt("keep.files")))
                if seen is None:
                    self.unwatched.append(area)
                    continue
                self.before[area] = seen
                if self.opt("keep.change") is False and self.opt("keep.gone") is False:
                    continue                          # nothing is kept: it only looks, so that the model hears what its command did
                store, old, now = self._store(area), self._known(area), {}
                store.mkdir(parents=True, exist_ok=True)
                limit, room = float(self.opt("keep.copy")) * 1e6, float(self.opt("keep.gb")) * 1e9
                for path, (size, changed) in seen.items():
                    was, copy = old.get(path), store / _mark(path)
                    if was and was == [size, changed] and copy.exists():
                        now[path] = was
                        room -= size
                        continue
                    if size > limit or size > room or path.lower().endswith(MODELS):
                        if self.opt("keep.gone") is not False and not self.quiet.match(os.path.basename(path)):
                            self._link(path)
                        continue
                    try:
                        shutil.copyfile(path, copy)
                        now[path] = [size, changed]
                        room -= size
                    except OSError:             # open in another program
                        continue
                for path in old.keys() - now.keys():
                    (store / _mark(path)).unlink(missing_ok=True)
                temp = store / "list.tmp"
                temp.write_text(json.dumps(now), encoding="utf-8")
                temp.replace(store / "list.json")

    def _link(self, path: str) -> None:
        for home in (own_home.kept(self.base) / "undo" / "links", Path(path).parent / ".trash"):
            try:
                home.mkdir(parents=True, exist_ok=True)
                spot = home / _mark(path)
                if spot.exists() and not os.path.samefile(spot, path):
                    spot.unlink()
                if not spot.exists():              # one may be left when the file was open last time
                    os.link(path, spot)
                self.links[path] = spot
                return
            except OSError:                     # another disk, or a disk that cannot do this
                try:
                    home.rmdir()
                except OSError:
                    pass

    def finish(self, changes) -> tuple[str, dict]:
        """What is different now. changes: the undo record of this reply. Returns (a line for the model, the lists)."""
        made, changed, gone, lost = [], [], [], []
        with _lock, trash.many(self.base):
            for area, before in self.before.items():
                after = {} if not area.exists() else scan(area, self.skip, self._leave(area), int(self.opt("keep.files")) * 2)
                if after is None:
                    self.unwatched.append(area)
                    continue
                store, known = self._store(area), self._known(area)
                for path in sorted(before.keys() - after.keys()):
                    gone.append(path)
                    copy = self.links.pop(path, None) or (store / _mark(path) if path in known else None)
                    if not copy or not copy.exists() or not changes.deleted(Path(path), copy):
                        lost.append(path)
                for path in sorted(after.keys() & before.keys()):
                    if after[path] == before[path] or self.quiet.match(os.path.basename(path)):
                        continue
                    copy = store / _mark(path) if path in known else None
                    try:
                        if copy and copy.exists() and after[path][0] == before[path][0] and filecmp.cmp(copy, path, shallow=False):
                            continue                # only its date is new
                    except OSError:
                        pass
                    changed.append(path)
                    if not copy or not copy.exists() or not changes.replaced(Path(path), copy):
                        lost.append(path)
                new = sorted(after.keys() - before.keys())
                made += new
                for path in new[:MOST_NEW]:
                    changes.created(Path(path))
                lost += new[MOST_NEW:]
            for spot in self.links.values():
                try:
                    spot.unlink(missing_ok=True)
                    if spot.parent.name == ".trash":
                        spot.parent.rmdir()
                except OSError:
                    pass
            self.links = {}
        if changes.files:
            changes.close()
        own = [p for p in made if not p.endswith((".pyc", ".pyo"))]
        self.access.made(own, gone)
        return self._say(made, changed, gone, lost), {"made": made, "changed": changed, "gone": gone, "lost": lost}

    def _say(self, made: list, changed: list, gone: list, lost: list) -> str:
        def few(paths: list) -> str:
            names = [textfile.short(self.access, Path(p)) for p in paths[:8]]
            return f"{len(paths)} ({', '.join(names)}{', ...' if len(paths) > 8 else ''})" if paths else "0"

        where = ", ".join(str(a) for a in self.before) if made or changed or gone or not self.before else "the folders around it"      # a folder's name here was taken for the place it works in (12-26)
        said = f"Files in {where}: created {few(made)}, changed {few(changed)}, deleted {few(gone)}." if where else ""
        if lost:
            said += " Cannot be undone for: " + ", ".join(Path(p).name for p in lost[:6]) + ("..." if len(lost) > 6 else "") + "."
        for p in [p for p in [*changed, *made] if p.lower().endswith((".py", ".pyw", ".json"))][:12]:      # a script wrote main.py wrong, the tests do not start main.py, and nobody said a word (test "logs", 12-27)
            try:
                wrong = checks.fault(Path(p), Path(p).read_text(encoding="utf-8-sig")) if os.path.getsize(p) < 300_000 else ""
            except (OSError, ValueError):
                continue
            if wrong:
                said += f"\n{textfile.short(self.access, Path(p))} IS BROKEN now: {wrong}"
        if self.unwatched:
            said += " NOT checked (too many files): " + ", ".join(map(str, self.unwatched)) + "."
        return said.strip()
