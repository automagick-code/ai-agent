"""Walking through folders with thousands of files: very long paths (a copy of a copy of a copy) work, links are not followed, files that only lie in the cloud are not pulled down."""
from __future__ import annotations

import os
import stat
from pathlib import Path

VIDEO = {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".m4v", ".webm", ".flv", ".mpg", ".mpeg", ".ts", ".m2ts", ".mts", ".3gp", ".vob", ".ogv", ".asf", ".divx"}
SKIP = {"$recycle.bin", "system volume information", ".trash"}
_CLOUD = 0x1000 | 0x40000 | 0x400000                  # offline, recall on open, recall on data access


def long(path) -> str:
    """The way Windows takes paths of more than 260 letters."""
    text = str(path)
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    return "\\\\?\\UNC\\" + text[2:] if text.startswith("\\\\") else "\\\\?\\" + text


def tops(folders: list) -> list[Path]:
    """Without those that lie inside of another one: no file is counted twice."""
    all_ = list(dict.fromkeys(Path(f) for f in folders))
    return [f for f in all_ if not any(o in f.parents for o in all_)]


def files(folders: list, kinds: set | None = None, skip=(), stop=lambda: False, missed: list | None = None):
    """(path as text, stat) of every file. missed: what could not be read, in words."""
    missed, left = missed if missed is not None else [], [str(f) for f in reversed(tops(folders))]
    skip = {str(s) for s in skip}
    while left:
        folder = left.pop()
        if stop():
            return
        try:
            with os.scandir(long(folder)) as rows:
                inside = sorted(rows, key=lambda e: e.name)
        except OSError as exc:
            missed.append(f"{folder}: {exc.strerror or exc}")
            continue
        deeper = []
        for e in inside:
            path = os.path.join(folder, e.name)
            try:
                if e.is_symlink() or getattr(e, "is_junction", lambda: False)():
                    continue
                if e.is_dir(follow_symlinks=False):
                    if e.name.lower() not in SKIP and path not in skip:
                        deeper.append(path)
                    continue
                if kinds and os.path.splitext(e.name)[1].lower() not in kinds:
                    continue
                st = os.stat(long(path))              # e.stat() has no number of the file on Windows
            except OSError as exc:
                missed.append(f"{path}: {exc.strerror or exc}")
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            if getattr(st, "st_file_attributes", 0) & _CLOUD:
                missed.append(f"{path}: lies only in the cloud, not looked at")
                continue
            yield path, st
        left.extend(reversed(deeper))
