"""MAY A FOLDER OF A CHAT GO? The questions about the folder itself, for core/chat_folder.py: where it stands, links and junctions, what he opened or locked. Not sure = Unsure, and it stays."""
from __future__ import annotations

import os
from pathlib import Path

from . import home

FILLED = {"__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", ".mypy_cache"}      # programs fill these by themselves and can make them again
MOST = 20_000                                         # more files than this: not looked at, so it stays


class Unsure(Exception):
    """Why it stays."""


def link(path: Path) -> bool:
    return path.is_symlink() or getattr(os.path, "isjunction", lambda p: False)(path)


def same(a, b) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def within(path, top) -> bool:
    a, b = os.path.normcase(str(path)), os.path.normcase(str(top))
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


def files_in(top: Path) -> list[Path]:
    """Every file, without going into what programs fill. A link anywhere: Unsure."""
    out, todo = [], [top]
    while todo:
        with os.scandir(todo.pop()) as inner:
            for x in inner:
                path = Path(x.path)
                if link(path):
                    raise Unsure(f"there is a link to another place in it ({path.name})")
                if x.is_dir(follow_symlinks=False):
                    todo += [] if x.name in FILLED else [path]
                else:
                    out.append(path)
        if len(out) > MOST:
            raise Unsure("it holds too many files to look at")
    return out


def safe(base, folder: Path, access) -> None:
    """The folder itself: one the app made, straight in AI-Projects or trials/work, no link on the way, nothing he opened or locked."""
    tops = [w for w in (home.work(base), home.work(base, True)) if w]
    if not any(same(folder.parent, w.resolve()) and not link(w) for w in tops) or folder.name.startswith(("_", ".")):
        raise Unsure("it is not in the app's own place for projects")
    if link(folder) or not same(folder.resolve(), folder):
        raise Unsure("it is a link to another place")
    if any(within(p, folder) for p in access.listed):
        raise Unsure("you opened this folder yourself on the Tools page")
    if any(within(p, folder) or within(folder, p) for p in access.locks()):
        raise Unsure("you locked something in it")
