"""A new test that shows a change has to fail on the program as it was before (agreed 12-25). The app tries it: a copy of the project with the OLD program and the NEW tests.
It only says what it saw. A test may also be there to guard what must stay, so nothing is refused, and whatever the app is not sure of is left unsaid."""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from . import checks

FILES, BYTES, ONE = 1500, 20_000_000, 400_000         # a bigger project is not copied
SECONDS = 60


def keep(root: Path, files: list[str]) -> str:
    """The program as it is before the first change, in a folder of its own. "" = too big."""
    total = 0
    if len(files) > FILES:
        return ""
    for gone in Path(tempfile.gettempdir()).glob("agent_before_*"):      # those of old jobs
        if time.time() - gone.stat().st_mtime > 3 * 86400:
            shutil.rmtree(gone, ignore_errors=True)
    to = Path(tempfile.mkdtemp(prefix="agent_before_"))
    for name in files:
        try:
            size = (root / name).stat().st_size
            if size > ONE:
                continue
            total += size
            if total > BYTES:
                shutil.rmtree(to, ignore_errors=True)
                return ""
            (to / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / name, to / name)
        except OSError:
            continue
    return str(to)


def changed(root: Path, old: Path, tests: list[str]) -> bool:
    """Was the program itself changed, not only its tests? A program that is new has nothing old to try it on."""
    for path in old.rglob("*.py"):
        name = path.relative_to(old).as_posix()
        if name in tests:
            continue
        try:
            if (root / name).read_bytes() != path.read_bytes():
                return True
        except OSError:                               # it was deleted
            return True
    return False


def look(root: Path, before: str, tests: list[str], new: dict[str, list[str]]) -> str:
    """tests: the test files as they are now. new: {test file: names of the tests that were not there}. The line for the worker, or ""."""
    old = Path(before) if before else None
    count = sum(map(len, new.values()))
    if not old or not old.is_dir() or not count or not changed(root, old, tests):
        return ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        there = Path(folder) / root.name
        shutil.copytree(old, there)
        for name in tests:
            try:
                (there / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / name, there / name)
            except OSError:
                return ""
        first = next(iter(new))
        found = checks.find_tests(there / first, there) or checks.find_tests(there / Path(first).parent.parent / "x.py", there)
        if not found:
            return ""
        got = checks.run_tests(*found, seconds=SECONDS)
    if "none" in got or got.get("crashed") or not got.get("ran"):
        return ""
    failed = " ".join(got.get("failed") or {})
    if any(n.split(".")[-1] in failed or Path(f).stem in failed for f, names in new.items() for n in names):
        return ""
    names = [n for ns in new.values() for n in ns]
    return (f"The app tried the new test{'s' if count > 1 else ''} on the program as it was before your change: {', '.join(names[:6])}{' ...' if count > 6 else ''}: all pass there too, so they do not show the change. "
            "Is one of them meant to show it, make it fail on the old program. Are they only there to guard what must stay, all is well.")
