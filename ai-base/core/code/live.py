"""The live trace: runs a Python script or test file and lists which project functions really ran, in order."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import shell
from . import views

SECONDS, LIMIT = 60, 60_000


def python_for(root: Path) -> str:
    """The project's own Python if it has one, else the app's."""
    for folder in (".venv", "venv"):
        for tail in ("Scripts/python.exe", "bin/python"):
            if (root / folder / tail).is_file():
                return str(root / folder / tail)
    exe = Path(sys.executable)
    plain = exe.with_name("python.exe")
    return str(plain if exe.name.lower() == "pythonw.exe" and plain.is_file() else exe)


def _tops(path: Path, root: Path) -> list[str]:
    """Where its imports start: the folder above its package or tests folder."""
    top = path.parent
    while top != root and root in top.parents and ((top / "__init__.py").is_file()
                                                   or top.name.lower() in ("test", "tests", "tasks")):
        top = top.parent
    return list(dict.fromkeys([str(top), str(path.parent), str(root)]))


def is_tests(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "TestCase" in text and "unittest" in text


def run(root: Path, path: Path, args: str = "", only: str = "", seconds: int = SECONDS) -> tuple[list, str, str]:
    """(calls, how it ended, its last output). only: one test's name."""
    if path.suffix.lower() not in (".py", ".pyw") or not path.is_file():
        raise ValueError("op live runs one Python file: give path (a script or a test file).")
    tops, tests = _tops(path, root), is_tests(path)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        out, job, said = Path(folder) / "calls.txt", Path(folder) / "job.json", Path(folder) / "said.txt"
        out.touch()
        words = [w.strip("\"") for w in shlex.split(str(args or ""), posix=False)]
        job.write_text(json.dumps({"root": str(root), "out": str(out), "file": str(path), "args": words, "top": tops,
                                   "tests": tests, "only": str(only or ""), "limit": LIMIT}), encoding="utf-8")
        with said.open("wb") as screen:
            process = subprocess.Popen([python_for(root), "-I", "-X", "utf8", str(Path(__file__).with_name("tracer.py")), str(job)],
                                       cwd=tops[0], stdin=subprocess.DEVNULL, stdout=screen, stderr=subprocess.STDOUT,
                                       start_new_session=os.name != "nt",
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                code = process.wait(timeout=seconds)
                ended = "It ended normally." if code == 0 else f"It ended with an error (exit code {code})."
            except subprocess.TimeoutExpired:
                shell._kill(process)
                ended = f"Stopped after {seconds} seconds (it was still running)."
        calls = []
        for line in out.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                calls.append(json.loads(line))
            except ValueError:               # cut off in the middle when it was stopped
                continue
        text = said.read_text(encoding="utf-8", errors="replace").strip()
    return calls, ended, text


def _part(calls: list, name: str) -> list:
    """Only the calls made by the first run of *name* (and itself)."""
    want = name.split(":")[-1].removesuffix("()")
    at = next((i for i, c in enumerate(calls) if c[4] == want or c[4].endswith("." + want)
               or f"{c[2].rsplit('/', 1)[-1].rsplit('.', 1)[0]}.{c[4]}" == want), None)
    if at is None:
        raise views.Miss(f"{name} did not run. These did: " + ", ".join(dict.fromkeys(c[4] for c in calls[:400]))[:1500])
    level, out = calls[at][0], [calls[at]]
    for c in calls[at + 1:]:
        if c[1] == calls[at][1]:
            if c[0] <= level:
                break
            out.append(c)
    return [[c[0] - level] + c[1:] for c in out]


def tell(calls: list, ended: str, said: str, name: str = "", limit: int = views.LINES) -> str:
    total = len(calls)
    if name:
        calls = _part(calls, name)
    deepest = max((c[0] for c in calls), default=0)
    for depth in range(deepest, -1, -1):             # leave out the deepest calls until it fits
        rows, last = [], None
        for c in calls:
            if c[0] > depth:
                continue
            key = (c[0], c[1], c[2], c[4])
            if key == last:                          # the same call again
                rows[-1][1] += 1
                continue
            last = key
            rows.append([f"{'  ' * c[0]}{c[4]} ({c[2]}:{c[3]})" + ("" if c[1] else "  [other thread]"), 1])
        if len(rows) <= limit:
            break
    lines = [text + (f"  x{n}" if n > 1 else "") for text, n in rows[:limit]]
    head = [f"{ended} {total} project calls" + (f"; this is the part under {name}:" if name else ":")]
    if total >= LIMIT:
        head.append("(only the first part was recorded)")
    if depth < deepest:
        head.append("(deeper calls left out; give name = a function to see inside it)")
    if len(rows) > limit:
        lines.append(f"[{len(rows) - limit} more]")
    tail = f"\nLast output:\n{said[-900:]}" if said else ""
    return "\n".join(head + (lines or ["(no project function ran)"])) + tail
