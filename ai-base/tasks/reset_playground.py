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
         "round5": "lending in, one bug no test catches.",
         "round6": "lending in and working, plus a pretend PC in ops/ (status / install / remove / set; nothing real is installed).",
         "round7": "lending in and working, plus a year of loans in data/loans.csv (for questions about numbers).",
         "round8": "lending in and working, plus made-up team notes in notes/ (for research across files)."}


# round8: made-up team notes. The late-fee rule changes over time (the newest note wins), one exception comes by email,
# and a printing fee in an unrelated note is a distractor. The bench checks the doc against these facts.
NOTES = {
    "notes/2026-01-12_meeting.md": "# Team meeting 12 January 2026\n\nPresent: Ann, Bob, Cy.\n\n- New shelf labels: Bob orders them.\n"
        "- Late fees: Cy proposed 0.10 per day for overdue books. No decision yet; we come back to it in February.\n"
        "- The loan period stays 14 days.\n",
    "notes/2026-02-03_meeting.md": "# Team meeting 3 February 2026\n\nPresent: Ann, Cy, Dee.\n\n"
        "- Decided: late fee of 0.10 per day for each overdue book, no upper limit.\n- Reservations: postponed to spring.\n",
    "notes/2026-03-02_meeting.md": "# Team meeting 2 March 2026\n\nPresent: Ann, Bob, Cy, Dee.\n\n"
        "- Late fees: 0.10 per day does not cover the reminder letters. Decided: from 1 April 2026 the late fee is 0.25 per day, "
        "capped at 5.00 per book. This replaces the February rule.\n- Holiday hours: see misc.md.\n",
    "notes/2026-03-20_email.md": "From: Dee\nTo: Ann\nSubject: children's books\n\nDee: Do late fees apply to children's books too?\n\n"
        "Ann (reply, 21 March): No. Children's books have no late fee at all. Please add that to the rules.\n",
    "notes/misc.md": "# Misc\n\n- Holiday hours: closed 24-26 December.\n- Printing costs 0.05 per page (this is not a late fee).\n"
        "- Coffee machine: Bob fixes it.\n",
}


def loans_csv() -> str:
    """A fixed, made-up year of loans (same every reset, so the bench knows the answers)."""
    import random
    rnd = random.Random(2026)
    people, titles = ["Ann", "Bob", "Cy", "Dee", "Eli"], ["Dune", "Emma", "Ulysses", "Beloved", "Kindred", "Neuromancer"]
    rows = ["title,person,month,days_out"]
    for month in range(1, 13):
        for _ in range(rnd.randint(4, 9)):
            rows.append(f"{rnd.choice(titles)},{rnd.choice(people)},{month},{rnd.randint(2, 30)}")
    return "\n".join(rows) + "\n"

OPS = '''"""A pretend PC for the bench. Nothing real is installed: everything goes into env.json next to this file.
Usage: python ops/ops.py status | install NAME [VERSION] | remove NAME | set KEY VALUE"""
import json
import sys
from pathlib import Path

ENV = Path(__file__).with_name("env.json")
KNOWN = {"requests": "2.32.3", "rich": "13.9.4", "pytest": "8.3.4"}


def main(argv):
    env = json.loads(ENV.read_text(encoding="utf-8"))
    cmd = argv[0] if argv else "status"
    if cmd == "status":
        print(json.dumps(env, indent=1, sort_keys=True))
        return 0
    if cmd in ("install", "remove") and len(argv) < 2:
        print(f"ERROR: {cmd} needs a package name")
        return 2
    if cmd == "install":
        name = argv[1]
        if name not in KNOWN:
            print(f"ERROR: no package called {name} (known: {', '.join(sorted(KNOWN))})")
            return 1
        env["installed"][name] = argv[2] if len(argv) > 2 else KNOWN[name]
        print(f"OK: {name} {env['installed'][name]} installed")
    elif cmd == "remove":
        if env["installed"].pop(argv[1], None) is None:
            print(f"ERROR: {argv[1]} is not installed")
            return 1
        print(f"OK: {argv[1]} removed")
    elif cmd == "set":
        if len(argv) < 3:
            print("ERROR: set needs KEY VALUE")
            return 2
        if argv[1] not in env["settings"]:
            print(f"ERROR: no setting called {argv[1]} (settings: {', '.join(sorted(env['settings']))})")
            return 1
        env["settings"][argv[1]] = argv[2]
        print(f"OK: {argv[1]} = {argv[2]}")
    else:
        print(f"ERROR: unknown command {cmd} (status, install, remove, set)")
        return 2
    ENV.write_text(json.dumps(env, indent=1, sort_keys=True) + "\\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''
ENV = '{\n "installed": {"pytest": "7.0.0"},\n "settings": {"log_level": "info", "port": "8000"}\n}\n'


def files(mode: str, folder: Path) -> dict[str, str]:
    out = dict(ROUND1)
    if mode != "round1":
        for name, swaps in FIXES.items():
            for old, new in swaps:
                if old not in out[name]:
                    raise SystemExit(f"Cannot make round 2: {name} no longer has the text to fix. tests/shelf_source.py changed?")
                out[name] = out[name].replace(old, new)
    if mode in ("round3", "round4", "round5", "round6", "round7", "round8"):
        from tasks import bench_hard
        out = bench_hard.build("round4" if mode in ("round6", "round7", "round8") else mode, out)
    if mode == "round8":
        out.update(NOTES)
    if mode == "round7":
        out["data/loans.csv"] = loans_csv()
    if mode == "round6":
        out["ops/ops.py"], out["ops/env.json"] = OPS, ENV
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
