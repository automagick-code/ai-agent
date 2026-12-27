"""BACKUP (his word, 12-27): one .zip in a folder he picks, so that he can take the app off, delete its folder, and have everything back. Which parts there are: backup_parts.py. Putting it back: restore.py.
The app goes on while it is made. Databases are copied through SQLite's own backup, never as a file that is being written. The file gets its name only when it is whole and was read once from beginning to end.
Beside the files a manifest.json: version of the app, date, the places everything stood in, how many files and bytes each part has, and what was left out."""
from __future__ import annotations

import getpass
import json
import os
import platform
import re
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path

from . import backup_parts, tool_cards_copy, which_copy
from .store import JsonStore

FORMAT, MANIFEST = 1, "manifest.json"
PACKED = (".zip", ".7z", ".gz", ".jpg", ".jpeg", ".png", ".webp", ".mp3", ".mp4", ".mkv", ".flac", ".m4a", ".ogg", ".exe", ".whl", ".pdf")
STATE = {"last": 0, "tried": 0, "file": "", "folder": "", "said": "", "wrong": "", "restored": None}


class Stopped(ValueError):
    pass


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "backup.json", STATE)


def who() -> str:
    """Keys and passwords only open for the same user on the same PC."""
    try:
        return f"{getpass.getuser()} on {platform.node()}"
    except (OSError, KeyError, ImportError):
        return platform.node()


def good_folder(base, folder) -> Path:
    """Not inside of what he may delete later."""
    text = str(folder or "").strip().strip('"')
    path = Path(text)
    if not text or not path.is_absolute() or not path.is_dir():
        raise ValueError("Choose a folder that is there.")
    here = os.path.normcase(os.path.realpath(path))
    for name, top in backup_parts.places(base).items():
        top = os.path.normcase(os.path.realpath(top)) if top else ""
        if name != "work" and top and (here == top or here.startswith(top.rstrip("\\/") + os.sep)):
            raise ValueError("That folder belongs to the app. If it is deleted, the backup goes with it. Choose one outside, best on another drive.")
    return path


def _is_db(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(16) == b"SQLite format 3\0"


def database(path: str, to) -> None:
    """A whole copy of a database that is in use."""
    plain = path[4:] if path.startswith("\\\\?\\") and not path.startswith("\\\\?\\UNC") else path
    with closing(sqlite3.connect(Path(plain).as_uri() + "?mode=ro", uri=True, timeout=20)) as a, closing(sqlite3.connect(to)) as b:
        a.backup(b)


def _json(path: str) -> bytes:
    """A list that is being written at this moment is read again."""
    for n in range(6):
        with open(path, "rb") as f:
            data = f.read()
        try:
            json.loads(data)
            break
        except ValueError:
            time.sleep(.05 * (n + 1))
    return data


class _Writer:
    def __init__(self, z, spare: str, own: bool) -> None:
        self.z, self.spare, self.own, self.dbs = z, spare, own, set()

    def put(self, path: str, name: str, size: int) -> int:
        """own: files of the app itself, not of his projects: there a database is always copied through SQLite."""
        if size < 0:
            self.z.writestr(zipfile.ZipInfo(name + "/"), b"")
            return 0
        if re.search(r"-(wal|shm|journal)$", path) and path.rsplit("-", 1)[0] in self.dbs:
            return -1                                 # its content is in the copy of the database
        low, how = path.lower(), zipfile.ZIP_DEFLATED
        if size > 100 and (self.own or os.path.exists(path + "-wal") or os.path.exists(path + "-journal")) and _is_db(path):
            temp = os.path.join(self.spare, "db")
            try:
                database(path, temp)
                self.z.write(temp, name)
                self.dbs.add(path)
                return os.path.getsize(temp)
            except sqlite3.Error:                     # broken: then as it is
                pass
            finally:
                if os.path.exists(temp):
                    os.unlink(temp)
        if self.own and low.endswith(".json") and size < 50_000_000:
            data = _json(path)
            info = zipfile.ZipInfo.from_file(path, name, strict_timestamps=False)
            self.z.writestr(info, data, how, 3)
            return len(data)
        self.z.write(path, name, zipfile.ZIP_STORED if low.endswith(PACKED) else how, 3)
        return self.z.getinfo(name).file_size


def _checked(file: Path, count: int, say, stop) -> None:
    """Read once from beginning to end: every file has its checksum in the .zip."""
    with zipfile.ZipFile(file) as z:
        rows = z.infolist()
        if len(rows) != count:
            raise ValueError("The backup is not whole.")
        for n, item in enumerate(rows):
            if n % 50 == 0:
                say("Checking the file", n, count)
                if stop():
                    raise Stopped("Stopped. No backup was made.")
            with z.open(item) as f:
                while f.read(1 << 20):
                    pass


def make(base, folder, parts, kind: str = "backup", only=None, say=lambda *_: None, stop=lambda: False) -> dict:
    """{file, size, files, missed}. only: names of projects, when not all of them are wanted. kind stands in the name of the file: backup, auto backup, before restore."""
    base, folder = Path(base), Path(folder)
    parts = [p for p in backup_parts.PARTS if p in parts]
    if not parts:
        raise ValueError("Tick at least one part.")
    while (folder / (name := f"{which_copy.title(base)} {kind} {time.strftime('%Y-%m-%d %H%M%S')}.zip")).exists():
        time.sleep(.2)
    file, half, missed, counts, names, seen = folder / name, folder / (name + ".part"), [], {}, 0, set()
    say("Counting", 0, 0)
    rows = {p: list(backup_parts.files(base, p, missed, only if p == "projects" else None)) for p in parts}
    total, done = sum(len(r) for r in rows.values()), 0
    try:
        with tempfile.TemporaryDirectory(prefix="symphony-") as spare, zipfile.ZipFile(half, "w", zipfile.ZIP_DEFLATED, compresslevel=3, strict_timestamps=False) as z:
            for part, all_ in rows.items():
                writer, n, size = _Writer(z, spare, part in ("settings", "chats")), 0, 0
                for path, inside, length in all_:
                    if done % 20 == 0:
                        say(f"{backup_parts.PARTS[part]}: {inside.split('/', 1)[-1][-80:]}", done, total)
                        if stop():
                            raise Stopped("Stopped. No backup was made.")
                    done += 1
                    if not backup_parts.safe(inside) or inside.lower() in seen:
                        missed.append(f"{inside}: a name Windows can not write")
                        continue
                    seen.add(inside.lower())
                    try:
                        put = writer.put(path, inside, length)
                    except (OSError, UnicodeError) as exc:
                        if getattr(exc, "errno", 0) == 28:
                            raise ValueError("There is not enough room in that folder.") from exc
                        if not os.path.exists(path):  # it went in this moment
                            continue
                        missed.append(f"{inside}: {getattr(exc, 'strerror', '') or exc}")
                        continue
                    if put >= 0:
                        n, size, names = n + (length >= 0), size + put, names + 1
                if part == "settings" and tool_cards_copy.write(base, os.path.join(spare, "cards.db")):
                    z.write(os.path.join(spare, "cards.db"), f"settings/{tool_cards_copy.NAME}")
                    n, size, names = n + 1, size + os.path.getsize(os.path.join(spare, "cards.db")), names + 1
                counts[part] = {"files": n, "size": size}
            z.writestr(MANIFEST, json.dumps({"format": FORMAT, "app": "Symphony", "version": which_copy.version(base)["version"], "at": time.time(), "made": time.strftime("%Y-%m-%d %H:%M"), "kind": kind, "who": who(),
                                             "places": backup_parts.places(base), "parts": counts, "left_out": missed[:200], "left_out_count": len(missed)}, ensure_ascii=False, indent=1))
        _checked(half, names + 1, say, stop)
        os.replace(half, file)
    except OSError as exc:
        raise ValueError("There is not enough room in that folder." if exc.errno == 28 else f"The backup could not be written: {exc}") from exc
    finally:
        half.unlink(missing_ok=True)
    return {"file": str(file), "size": file.stat().st_size, "files": sum(c["files"] for c in counts.values()), "missed": missed}


def tidy(base, folder, keep: int) -> int:
    """Only backups the app made by itself, and only of this copy of the app."""
    like = re.compile(re.escape(which_copy.title(base)) + r" auto backup \d{4}-\d\d-\d\d \d{6}\.zip")
    old = sorted((p for p in Path(folder).iterdir() if like.fullmatch(p.name)), key=lambda p: p.name)[:-max(1, int(keep))]
    for p in old:
        p.unlink(missing_ok=True)
    return len(old)
