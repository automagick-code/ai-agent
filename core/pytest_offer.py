"""PYTEST FOR ONE PROJECT (his word 12-30): some tests need the real pytest, small_tests.py can not run them. Nothing is installed by itself: he gets ONE offer for a project, a line in the chat with a button. "No" counts for that project; the button stays in the window "About this project".
It goes into the Python the project's tests run with. Has the project one of its own (.venv), nobody else is touched; else he is told first which Python that is.
config/pytest_offers.json: folder -> {is: offered, no or done, at}."""
from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path

from . import desk_build, jobkill
from .code.live import python_for
from .store import JsonStore

SECONDS = 300
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "pytest_offers.json")


def _python(python: str, *args, seconds: int = 60) -> tuple[int, str]:
    """-I and an empty folder: a file pip.py in the project is never started in place of pip."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try:
            p = subprocess.Popen([python, "-I", *args], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=QUIET)
            jobkill.attach(p)
            try:
                said = p.communicate(timeout=seconds)[0]
            except subprocess.TimeoutExpired:
                p.kill()
                p.communicate()
                return 1, f"it was not finished after {seconds} seconds"
        except OSError as exc:
            return 1, str(exc)
    return p.returncode, said.decode("utf-8", "replace").strip()


def where(home) -> dict:
    """{home, python, own}: the Python it would go into, and whether that belongs to this project alone."""
    python = python_for(Path(home))
    return {"home": str(home), "python": python, "own": Path(home) in Path(python).parents}


def due(base, home) -> dict | None:
    """The offer for the chat, once for a project. None: he was asked already, or this Python can install nothing."""
    if str(home) in _store(base).load():
        return None
    at = where(home)
    if _python(at["python"], "-m", "pip", "--version")[0]:
        return None
    _store(base).change(lambda _d: {str(home): {"is": "offered", "at": time.time()}})
    return at


def no(base, home) -> None:
    _known(base, home)
    _store(base).change(lambda _d: {str(home): {"is": "no", "at": time.time()}})


def _known(base, home) -> None:
    """Only folders the app offered it for itself: the page can not name just any place."""
    if str(home) not in _store(base).load():
        raise ValueError("The app has not offered pytest for this folder.")


def install(base, home, python: str) -> str:
    """python: the one he was shown. It is another one by now: he is asked again."""
    _known(base, home)
    at = where(home)
    if python != at["python"]:
        raise ValueError(f"The tests of this project run with another Python now: {at['python']}. Open \"About this project\" and press the button there.")
    if not desk_build.has_pytest(Path(home)):
        code, said = _python(at["python"], "-m", "pip", "install", "--no-input", "--disable-pip-version-check", "pytest", seconds=SECONDS)
        if code:
            raise ValueError(f"pytest was not installed: {said.splitlines()[-1][:300] if said else 'pip gave no reason'}")
    _store(base).change(lambda _d: {str(home): {"is": "done", "at": time.time()}})
    return "pytest is installed for this project. From the next change on all its tests run."


def view(base, folder) -> list[dict]:
    """For the window of a project: every folder of it that wanted pytest and has none."""
    if not folder:
        return []
    top, out = Path(folder), []
    for home, d in _store(base).load().items():
        if isinstance(d, dict) and (Path(home) == top or top in Path(home).parents) and os.path.isdir(home) and not desk_build.has_pytest(Path(home)):
            out.append({**where(home), "is": d.get("is"), "name": Path(home).name})
    return out
