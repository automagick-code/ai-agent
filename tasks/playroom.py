"""A fresh folder for one test, with a runner that can not change anything outside of it, and the looks into it afterwards that the hidden checks need.
The user's settings are read, never written: the locks hold only for the runner made here, so there is nothing to put back, whatever happens."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from core import permissions, runner, undo
from core.options import PLACES

PLAY = Path.home() / "playground" / "_lang"               # old runs that can be gone on with ("from") lie here, so the name stays
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SHUT = {**{f"file.{place[0]}.{way}": "no" for place in PLACES if place[0] not in ("mine", "project", "important") for way in ("change", "delete")},
        **{f"do.{act}": "no" for act in ("send", "download", "packages", "install", "admin", "registry", "stop", "power", "live", "discard")}}
RUN = "import sys, runpy; sys.dont_write_bytecode = True; sys.path[:0] = ['.']; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"


def put(root: Path, files: dict) -> None:
    for name, text in files.items():
        path = Path(root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text, encoding="utf-8")


def folder(files: dict) -> Path:
    """A new one, named after the time: a run in logs/compose/2026-12-24_205328 finds its files in 1224_205328."""
    root = first = PLAY / time.strftime("%m%d_%H%M%S")
    n = 0
    while root.exists():
        n += 1
        root = first.with_name(f"{first.name}-{n}")
    root.mkdir(parents=True)
    put(root, files)
    return root


def locked(settings: dict, root: Path) -> dict:
    """These settings, but only this folder is open, and nothing is installed, sent, downloaded or stopped."""
    return {**settings, "folders": [str(root)], "any_folder": False, "permissions": {"input": "off"}, "agent": {"plan.where": "test", **(settings.get("agent") or {}), **SHUT}}


def room(app, files: dict) -> SimpleNamespace:
    """root: the folder. desk: the app's own runner with its gate and its undo. access: what is allowed."""
    root = folder(files)
    settings = locked(app.settings.load(), root)
    access = permissions.Access(SimpleNamespace(base=app.base, settings=SimpleNamespace(load=lambda: settings)), "lang-try")
    access.roots = [root]                             # not trials/work before it: what an older test left there was found and taken for real (12-29), and every path went to the wrong place first
    return SimpleNamespace(root=root, desk=runner.Runner(app.base, access, undo.Changes(app.base, "lang-try")), access=access)


# ---------- looking into it afterwards ----------
def read(root: Path, name: str) -> str:
    try:
        return (root / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def runs(root: Path, *args) -> tuple[int, str]:
    done = subprocess.run([sys.executable, *args], cwd=root, capture_output=True, text=True, timeout=90, creationflags=QUIET)
    return done.returncode, done.stdout + done.stderr


def out_of(root: Path, *args) -> str:
    """What the program says when he starts it."""
    try:
        return runs(root, "-c", RUN, *args)[1].replace("\r\n", "\n")
    except subprocess.TimeoutExpired:
        return "it never ends"


def value(root: Path, code: str) -> str:
    """What this expression gives: "from shop import total" newline "total([1])"."""
    *first, last = code.strip().split("\n")
    try:
        return runs(root, "-c", "import sys; sys.dont_write_bytecode = True; sys.path.insert(0, '.')\n" + "\n".join(first) + f"\nprint(repr({last}))")[1].strip().replace("\r\n", "\n")
    except subprocess.TimeoutExpired:
        return "it never ends"


def tests_pass(root: Path, folder: str = "tests") -> bool:
    code, said = runs(root, "-c", f"import sys, unittest; sys.dont_write_bytecode = True; sys.path.insert(0, '.'); unittest.main(module=None, argv=['x', 'discover', '-s', '{folder}'])")
    return code == 0 and "Ran 0" not in said
