"""Reset the practice project "shelf" for a test round. One command either way:

    C:\\Users\\Ghost\\ai-agent\\python3152\\python.exe C:\\Users\\Ghost\\ai-agent\\ai-base\\tasks\\reset_playground.py round1
    C:\\Users\\Ghost\\ai-agent\\python3152\\python.exe C:\\Users\\Ghost\\ai-agent\\ai-base\\tasks\\reset_playground.py round2

round1 = the 4 planted bugs (4 tests fail).  round2 = those bugs fixed, no lending yet (all tests pass).
round3 / round4 / round5: lending already in (the bench's "hard" tests; see tasks/bench_hard.py).
Everything else in the folder (lending files, docs, leftovers) is removed. The folder is made if missing
(default C:\\Users\\Ghost\\playground; another folder can be given after the mode), and the app gets a project
called "playground" for it, so its chats and code map stay there.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]          # ai-base
sys.path.insert(0, str(BASE))

from tests.shelf_source import FILES as ROUND1      # noqa: E402  (the buggy version, also used by the app's tests)

PY = BASE.parent / "python3152" / "python.exe"
HERE = Path(__file__).resolve()
MARK = ".playground"                                 # only a folder with this mark (or a new / empty one) is ever wiped

FIXES = {                                           # file: [(buggy text, fixed text)]
    "shelf/books.py": [(
        "        if not digits.isdigit():\n            return False\n        total = sum((10 - i) * int(d) for i, d in enumerate(digits))\n",
        "        if not (digits[:9].isdigit() and (digits[9].isdigit() or digits[9] in \"xX\")):\n            return False\n"
        "        total = sum((10 - i) * (10 if d in \"xX\" else int(d)) for i, d in enumerate(digits))\n")],
    "shelf/store.py": [
        ("        \"\"\"False when there was no such book.\"\"\"\n        del self.books[title]\n",
         "        \"\"\"False when there was no such book.\"\"\"\n        if title not in self.books:\n            return False\n        del self.books[title]\n"),
        ("if name in b.author]", "if name.lower() in b.author.lower()]")],
    "shelf/report.py": [("key=lambda kv: kv[1]", "key=lambda kv: kv[0]")],
}


def readme(folder: Path) -> str:
    return (
        "# shelf (practice project for testing the agent)\n\n"
        "A tiny library for keeping track of books. Made on purpose with a few bugs.\n\n"
        "Run the tests (from this folder):\n\n"
        f"    {PY} -m unittest discover -s tests -t .\n\n"
        "Reset this project when the job is done (puts the bugs back), from this folder:\n\n"
        f"    {PY} reset_project.py\n\n"
        "Reset to the fixed version without lending (start of round 2):\n\n"
        f"    {PY} reset_project.py round2\n")


def helper() -> str:
    """reset_project.py in the playground itself, so "reset this project" is found right there (12-18: the model searched and gave up)."""
    return ('"""Reset this project. No word = round1 (the bugs back). round2 = fixed, no lending."""\n'
            "import os, subprocess, sys\n\n"
            f'SCRIPT = r"{HERE}"\n'
            'mode = sys.argv[1] if len(sys.argv) > 1 else "round1"\n'
            "sys.exit(subprocess.call([sys.executable, SCRIPT, mode, os.path.dirname(os.path.abspath(__file__))]))\n")


MODES = {"round1": "4 planted bugs, 4 tests fail.", "round2": "bugs fixed, no lending, all tests pass.",
         "round3": "lending in, 4 harder bugs, 4 tests fail.", "round4": "lending in and working, all tests pass.",
         "round5": "lending in, one bug no test catches."}


def files(mode: str, folder: Path) -> dict[str, str]:
    out = dict(ROUND1)
    if mode != "round1":
        for name, swaps in FIXES.items():
            for old, new in swaps:
                if old not in out[name]:
                    raise SystemExit(f"Cannot make round 2: {name} no longer has the text to fix. tests/shelf_source.py changed?")
                out[name] = out[name].replace(old, new)
    if mode in ("round3", "round4", "round5"):
        from tasks import bench_hard
        out = bench_hard.build(mode, out)
    out["README.md"] = readme(folder)
    out["reset_project.py"] = helper()
    out[MARK] = f"Made by {HERE.name} ({mode}). This folder is wiped and rewritten on every reset.\n"
    return out


def wipe(folder: Path) -> None:
    if not folder.exists():
        return
    things = [p for p in folder.iterdir()]
    if things and not (folder / MARK).exists() and not (folder / "shelf").is_dir():
        raise SystemExit(f"Not touched: {folder} has files but is not the playground (no {MARK} or shelf folder).")
    for p in things:
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink()


def project(folder: Path) -> str:
    """The app's project for this folder (made once)."""
    try:
        from core import memo, projects
        memo.open_db(BASE)
        projects.find_or_make("playground", str(folder))
        return "App project \"playground\" points at this folder."
    except Exception as exc:                         # the reset itself must not fail on this
        return f"(Could not set the app's project: {exc})"


def main(argv: list[str]) -> int:
    mode = (argv[1] if len(argv) > 1 else "").lower().replace(" ", "")
    if mode not in MODES:
        print(__doc__)
        return 2
    folder = Path(argv[2]).expanduser().resolve() if len(argv) > 2 else Path.home() / "playground"
    wipe(folder)
    for name, text in files(mode, folder).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"Reset {folder} to {mode}: {MODES[mode]}")
    print(project(folder))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
