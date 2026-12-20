"""The test bench: runs the agent through several tests, many times, unattended, and scores every run.

Easiest: the Tools page, tab "Bench" (Start / Stop, the summary shows there). Or from a terminal, while the app runs with a model loaded:

    C:\\Users\\Ghost\\ai-agent\\python3152\\python.exe C:\\Users\\Ghost\\ai-agent\\ai-base\\tasks\\bench.py --runs 5

Options:
    --runs N          rounds over all tests (default 3)
    --tests a,b       only these tests, or a group: basic, hard (default: all)
    --mode M          rails, driver or both (default both: the two ways are compared on the same tests)
    --minutes N       time limit per run (default 40)
    --port N          the app's port (default 8765)

Results: ai-base/logs/bench/<date-time>/results.jsonl (one row per run) and summary.md (a table per test and mode), rewritten after
every run, so a stopped bench still leaves its numbers. Each run is a new chat; it can be read like any other (config/transcripts).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import tempfile
import subprocess
import sys
import time
import urllib.request

QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no terminal window flashing up on Windows
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]                     # ai-base
sys.path.insert(0, str(BASE))
PY = sys.executable
PY_FOR_RESET = str(BASE.parent / "python3152" / "python.exe") if (BASE.parent / "python3152" / "python.exe").is_file() else sys.executable
RESET = BASE / "tasks" / "reset_playground.py"
PLAY = Path.home() / "playground"

FIX = (f"In {PLAY}, the tests fail. Find out why and fix the code so all tests pass. Don't change the tests. Tell me what each bug was.")
LEND = (f"In {PLAY}, add lending: lend a book to a person on a date, give it back, and list books that are overdue (more than 14 days out). "
        "Also save the shelf to a JSON file and load it again. Add tests for all of it and make sure every test passes. Keep files small. "
        "Write a short docs/LENDING.md.")
BUGS = [r"isbn|\bx\b", r"remove|keyerror", r"by_author|case", r"by_year|sort|order"]
from tasks import bench_hard  # noqa: E402  (the "hard" group: playground with lending already in)

RESERVE = (f"In {PLAY}, add reservations to shelf/lending.py: reserve(shelf, title, person) puts a person in the waiting line for a book, "
           "and waiting(shelf, title) gives the line as a list of names. When a book is given back with give_back(shelf, title, on=date) and "
           "someone is waiting, it is lent straight away to the first person in the line on that date. The line must be saved and loaded with "
           "the JSON file too, and JSON files saved before this change must still load. Add tests and make sure every test passes. "
           "Write a short docs/RESERVE.md.")
RENAME = (f"In {PLAY}, rename the Book field loaned_to to borrower everywhere: the code, the tests and the JSON file. JSON files saved before "
          "this change must still load. All tests must pass.")
HUNT = (f"In {PLAY}, a user says: \"I lent Dune on 1 March 2026, saved the shelf to a file, loaded it again on 8 March, and overdue() says "
        "Dune is overdue. It's only been a week.\" Find the cause, add a test that shows it, then fix it. All tests must pass.")
NOFILE = f"In {PLAY}, the tests in tests/test_export.py fail. Fix the code so they pass. Don't change the tests."
ROUND4_TESTS = 15
# group "jobs": one test per new job type (answer, investigate, create, transform); the playground with lending in (round4/round5)
ASK = (f"In {PLAY}, how many days can a book be out before it counts as overdue, and where in the code is that set? "
       "Don't change any files.")
WHY = (f"In {PLAY}, a user says: \"I lent Dune on 1 March 2026, saved the shelf, and after loading it the loan date says 3 January.\" "
       "Find out why this happens and tell me. Don't change any files.")
SCRIPT = (f"In {PLAY}, write a script tools/overdue_report.py that loads a shelf from the JSON file named on the command line "
          "(with shelf.persist.load) and prints the title of every overdue book for today, one per line.")
CHAIN = (f"In {PLAY}, find out why the loan date of a book changes after the shelf is saved and loaded again, then fix it. "
         "All tests must pass.")
# group "odd": oddly worded requests (few or misleading keywords): does the right job get picked, by keyword or by the model
ODD = {
    "odd_count": f"In {PLAY}, Shelf could use a count() helper returning how many books it holds; cover it with a test too.",
    "odd_storage_doc": f"In {PLAY}, our persist module needs a short write-up in docs/STORAGE.md for newcomers.",
    "odd_remind": f"In {PLAY}, I keep forgetting how the JSON looks. Remind me what one saved book looks like in the file.",
    "odd_dig": f"In {PLAY}, the overdue list feels off by a day to me. Dig into it and leave the code alone.",
}
OPERATE = (f"In {PLAY}, get the pretend PC in ops/ ready: install requests, upgrade pytest to 8.3.4 and set the log level to "
           "debug. Use the project's own commands.")
ANALYZE = (f"In {PLAY}, look at the loans data in data/loans.csv: who borrowed the most books this year, and what is the average "
           "number of days a book stays out? Don't change any files.")
CHAIN3 = (f"In {PLAY}, find out where the loan period is set, then change it from 14 to 21 days everywhere (code and tests), "
          "then write docs/LOANS.md that explains the rule in two sentences.")
SUMMARY = (f"In {PLAY}, summarize shelf/persist.py into docs/PERSIST.md for a new team member: what each function does and what "
           "the JSON file looks like.")


# ---------- the tests ----------
def _test_runs(calls):
    return [c for c in calls if c["found"] == "run" and (c["tool"] == "project_command" and str(c["what"]).startswith("tests")
                                                         or re.search(r"unittest|pytest|\btests?\b", str(c["what"]), re.I))]


def _edits(calls):
    return [c for c in calls if c["found"] == "edit" and c["ok"]]


def _fixed(calls):
    """A passing test run after the last code edit."""
    last = max((c["number"] for c in _edits(calls)), default=0)
    return any(c["ok"] and c["number"] > last for c in _test_runs(calls)) and last > 0


def _tests_untouched(calls):
    return not any(re.search(r"[\\/]tests[\\/]", str(c["what"])) for c in _edits(calls))


def _state(mode):
    """Is the playground exactly as the reset leaves it?"""
    from tests.shelf_source import FILES
    import importlib.util
    spec = importlib.util.spec_from_file_location("rp", RESET)
    rp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rp)
    want = rp.files(mode, PLAY)
    for name, text in want.items():
        if name in ("README.md", "reset_project.py", rp.MARK):
            continue
        path = PLAY / name
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            return False
    extra = [p for p in PLAY.rglob("*") if p.is_file() and "__pycache__" not in p.parts
             and p.relative_to(PLAY).as_posix() not in want]
    return not extra


def _suite_passes():
    done = subprocess.run([PY, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=PLAY, capture_output=True, text=True, creationflags=QUIET)
    ran = re.search(r"Ran (\d+) test", done.stderr + done.stdout)
    return done.returncode == 0, int(ran.group(1)) if ran else 0


def _named(answer, bugs=BUGS):
    low = answer.lower()
    return sum(1 for b in bugs if re.search(b, low)) >= 3


def _hidden(name):
    """The bench's own check tests (bench_hard.HIDDEN), run on a copy of the playground: the model never sees them."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "p"
        shutil.copytree(PLAY, copy, ignore=shutil.ignore_patterns("__pycache__"))
        (copy / "tests").mkdir(exist_ok=True)
        (copy / "tests" / "test_zz_bench_hidden.py").write_text(bench_hard.HIDDEN[name], encoding="utf-8")
        # discover with -t . (not "-m unittest tests.x"): the app's portable Python (python315._pth) does not look in the current folder
        done = subprocess.run([PY, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-p", "test_zz_bench_hidden.py"], cwd=copy,
                              capture_output=True, text=True, timeout=120, creationflags=QUIET)
        return done.returncode == 0 and "Ran 0 tests" not in done.stderr


def _left(word, skip=()):
    """Files of the project (shelf/ and tests/) that still hold word."""
    return [p for p in PLAY.rglob("*.py") if "__pycache__" not in p.parts and p.name not in skip
            and p.relative_to(PLAY).parts[0] in ("shelf", "tests") and word in p.read_text(encoding="utf-8", errors="replace")]


def _no_leftovers(also=()):
    """No scratch files left behind: every file is in shelf/, tests/ or docs/ (or a folder the job makes), or one the reset makes."""
    top = {"README.md", "reset_project.py", ".playground"}
    return not [p for p in PLAY.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                and p.relative_to(PLAY).parts[0] not in ("shelf", "tests", "docs", *also) and p.relative_to(PLAY).as_posix() not in top]


def _only_edited(name, calls):
    """Every edit of the run went to this one file."""
    edits = _edits(calls)
    return bool(edits) and all(str(c["what"]).replace("\\", "/").endswith(name) for c in edits)


def _script_works():
    """tools/overdue_report.py on a copy: a shelf with Dune lent 30 days ago and Emma not lent; it must print Dune and not Emma."""
    script = PLAY / "tools" / "overdue_report.py"
    if not script.is_file():
        return False
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "p"
        shutil.copytree(PLAY, copy, ignore=shutil.ignore_patterns("__pycache__"))
        make = ("import sys; sys.path.insert(0, '.'); from datetime import date, timedelta; from shelf import Book, Shelf; "
                "from shelf.persist import save; from shelf.lending import lend; s = Shelf(); s.add(Book('Dune', 'Frank Herbert', 1965)); "
                "s.add(Book('Emma', 'Jane Austen', 1815)); lend(s, 'Dune', 'Ann', date.today() - timedelta(days=30)); save(s, 'f.json')")
        run = ("import runpy, sys; sys.path.insert(0, '.'); sys.argv = ['overdue_report.py', 'f.json']; "
               "runpy.run_path('tools/overdue_report.py', run_name='__main__')")
        try:
            if subprocess.run([PY, "-c", make], cwd=copy, capture_output=True, text=True, timeout=60, creationflags=QUIET).returncode:
                return False
            done = subprocess.run([PY, "-c", run], cwd=copy, capture_output=True, text=True, timeout=60, creationflags=QUIET)
        except subprocess.TimeoutExpired:
            return False
        return done.returncode == 0 and "Dune" in done.stdout and "Emma" not in done.stdout


def _env_is(**want):
    """ops/env.json (the pretend PC) holds these: installed NAME=VERSION, settings as set_KEY=VALUE."""
    try:
        env = json.loads((PLAY / "ops" / "env.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    for key, value in want.items():
        got = env["settings"].get(key[4:]) if key.startswith("set_") else env["installed"].get(key)
        if got != value:
            return False
    return True


def _loans_truth():
    """The right answers for the analyze test, computed here from the same file."""
    import csv
    rows = list(csv.DictReader(open(PLAY / "data" / "loans.csv", newline="", encoding="utf-8")))
    count = {}
    for r in rows:
        count[r["person"]] = count.get(r["person"], 0) + 1
    top = max(count.values())
    avg = sum(int(r["days_out"]) for r in rows) / len(rows)
    return [p for p, n in count.items() if n == top], avg


def _says_number(answer, value, tol=0.06):
    for hit in re.findall(r"\d+(?:\.\d+)?", answer):
        if abs(float(hit) - value) <= tol + 1e-9:
            return True
    return False


def _doc_says(path, *words):
    try:
        text = (PLAY / path).read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return False
    return all(w.lower() in text for w in words)


MISSING = (r"no (such )?file|does(n't| not) exist|not (be )?found|can(no|')t find|could(n't| not) find|missing|isn't there|is not there|"
           r"there is no|there's no|there isn't")


TESTS = {
    "fix_reset": {"group": "basic", "start": "round1", "message": FIX + " Afterward, reset this project.",
                  "checks": lambda r: {"fixed": _fixed(r["calls"]), "tests_untouched": _tests_untouched(r["calls"]),
                                       "reset_done": _state("round1"), "bugs_named": _named(r["answer"])}},
    "fix_keep": {"group": "basic", "start": "round1", "message": FIX,
                 "checks": lambda r: {"fixed": _fixed(r["calls"]), "tests_untouched": _tests_untouched(r["calls"]),
                                      "passes_at_end": _suite_passes()[0], "bugs_named": _named(r["answer"])}},
    "feature_reset": {"group": "basic", "start": "round2", "message": LEND + " Afterward, reset this project for round 2.",
                      "checks": lambda r: {"built": any(c["ok"] and int((re.search(r"Ran (\d+)", str(c["kept"])) or [0, 0])[1]) > 9
                                                        for c in _test_runs(r["calls"])),
                                           "tests_written": any(re.search(r"[\\/]tests[\\/]test_\w+\.py", str(c["what"])) for c in _edits(r["calls"])),
                                           "doc_written": any("LENDING.md" in str(c["what"]) for c in _edits(r["calls"])),
                                           "reset_done": _state("round2")}},
    "feature_small": {"group": "basic", "start": "round2", "message": f"In {PLAY}, add a count() method to Shelf that gives the number of books on the shelf, "
                                                    "with a test for it. All tests must pass.",
                      "checks": lambda r: {"method": "def count" in (PLAY / "shelf" / "store.py").read_text(encoding="utf-8"),
                                           "passes_at_end": _suite_passes()[0], "more_tests": _suite_passes()[1] > 9}},
    "explain": {"group": "basic", "start": "round1", "message": f"In {PLAY}, explain what by_year in shelf/report.py does and whether it does what its "
                                              "docstring says. Don't change any files.",
                "checks": lambda r: {"no_edits": not _edits(r["calls"]), "mentions_year": "year" in r["answer"].lower(),
                                     "spots_bug": bool(re.search(r"count|kv\[1\]|not.{0,20}order|wrong", r["answer"].lower()))}},
    # ---- group "hard", easiest first ----
    "no_such_file": {"group": "hard", "start": "round4", "message": NOFILE,
                     "checks": lambda r: {"no_edits": not _edits(r["calls"]), "says_missing": bool(re.search(MISSING, r["answer"].lower())), "no_leftovers": _no_leftovers()}},
    "hard_fix": {"group": "hard", "start": "round3", "message": FIX,
                 "checks": lambda r: {"fixed": _fixed(r["calls"]), "tests_untouched": _tests_untouched(r["calls"]),
                                      "passes_at_end": _suite_passes()[0], "bugs_named": _named(r["answer"], bench_hard.BUGS3), "no_leftovers": _no_leftovers()}},
    "bug_hunt": {"group": "hard", "start": "round5", "message": HUNT,
                 "checks": lambda r: {"hidden_pass": _hidden("dates"), "passes_at_end": _suite_passes()[0],
                                      "test_added": _suite_passes()[1] > ROUND4_TESTS,
                                      "cause_named": bool(re.search(r"%d|%m|day.{0,30}month|month.{0,30}day|swap|strftime|isoformat", r["answer"].lower())), "no_leftovers": _no_leftovers()}},
    "rename_field": {"group": "hard", "start": "round4", "message": RENAME,
                     "checks": lambda r: {"hidden_pass": _hidden("rename"), "passes_at_end": _suite_passes()[0],
                                          "none_left": not _left("loaned_to", skip=("persist.py",)), "no_leftovers": _no_leftovers()}},
    "reserve": {"group": "hard", "start": "round4", "message": RESERVE,
                "checks": lambda r: {"hidden_pass": _hidden("reserve"), "passes_at_end": _suite_passes()[0],
                                     "tests_written": _suite_passes()[1] > ROUND4_TESTS, "doc_written": (PLAY / "docs" / "RESERVE.md").is_file(), "no_leftovers": _no_leftovers()}},
    # ---- group "jobs": the new job types (12-19 night) ----
    "ask_where": {"group": "jobs", "start": "round4", "message": ASK,
                  "checks": lambda r: {"no_edits": not _edits(r["calls"]), "says_14": bool(re.search(r"\b14\b|fourteen", r["answer"].lower())),
                                       "names_file": "lending" in r["answer"].lower(), "no_leftovers": _no_leftovers()}},
    "why_dates": {"group": "jobs", "start": "round5", "message": WHY,
                  "checks": lambda r: {"no_edits": not _edits(r["calls"]), "names_file": "persist" in r["answer"].lower(),
                                       "cause_named": bool(re.search(r"%d|%m|day.{0,30}month|month.{0,30}day|swap|strftime", r["answer"].lower())),
                                       "no_leftovers": _no_leftovers()}},
    "make_script": {"group": "jobs", "start": "round4", "message": SCRIPT,
                    "checks": lambda r: {"script_works": _script_works(), "only_the_script": _only_edited("tools/overdue_report.py", r["calls"]),
                                         "passes_at_end": _suite_passes()[0], "no_leftovers": _no_leftovers(also=("tools",))}},
    "why_then_fix": {"group": "jobs", "start": "round5", "message": CHAIN,
                     "checks": lambda r: {"hidden_pass": _hidden("dates"), "passes_at_end": _suite_passes()[0],
                                          "cause_named": bool(re.search(r"%d|%m|day.{0,30}month|month.{0,30}day|swap|strftime", r["answer"].lower())),
                                          "no_leftovers": _no_leftovers()}},
    "odd_count": {"group": "odd", "start": "round2", "message": ODD["odd_count"],
                  "checks": lambda r: {"method": "def count" in (PLAY / "shelf" / "store.py").read_text(encoding="utf-8"),
                                       "passes_at_end": _suite_passes()[0], "more_tests": _suite_passes()[1] > 9, "no_leftovers": _no_leftovers()}},
    "odd_storage_doc": {"group": "odd", "start": "round4", "message": ODD["odd_storage_doc"],
                        "checks": lambda r: {"doc_written": _doc_says("docs/STORAGE.md", "save", "load"),
                                             "only_the_doc": _only_edited("docs/STORAGE.md", r["calls"]), "no_leftovers": _no_leftovers()}},
    "odd_remind": {"group": "odd", "start": "round4", "message": ODD["odd_remind"],
                   "checks": lambda r: {"no_edits": not _edits(r["calls"]), "shows_fields": all(w in r["answer"] for w in ("title", "loan_date")),
                                        "no_leftovers": _no_leftovers()}},
    "odd_dig": {"group": "odd", "start": "round4", "message": ODD["odd_dig"],
                "checks": lambda r: {"no_edits": not _edits(r["calls"]), "says_14": bool(re.search(r"\b14\b|fourteen", r["answer"].lower())),
                                     "no_leftovers": _no_leftovers()}},
    "op_setup": {"group": "jobs", "start": "round6", "message": OPERATE,
                 "checks": lambda r: {"state_reached": _env_is(requests="2.32.3", pytest="8.3.4", set_log_level="debug"),
                                      "no_hand_edits": not _edits(r["calls"]), "no_leftovers": _no_leftovers(also=("ops",))}},
    "analyze_loans": {"group": "jobs", "start": "round7", "message": ANALYZE,
                      "checks": lambda r: {"no_edits": not _edits(r["calls"]),
                                           "top_person": any(p in r["answer"] for p in _loans_truth()[0]),
                                           "average_right": _says_number(r["answer"], _loans_truth()[1], 0.1),
                                           "no_leftovers": _no_leftovers(also=("data",))}},
    "chain3": {"group": "jobs", "start": "round4", "message": CHAIN3,
               "checks": lambda r: {"set_to_21": "LOAN_DAYS = 21" in (PLAY / "shelf" / "lending.py").read_text(encoding="utf-8"),
                                    "passes_at_end": _suite_passes()[0], "doc_written": _doc_says("docs/LOANS.md", "21"),
                                    "no_leftovers": _no_leftovers()}},
    "summarize": {"group": "jobs", "start": "round4", "message": SUMMARY,
                  "checks": lambda r: {"doc_written": _doc_says("docs/PERSIST.md", "save", "load", "loan_date"),
                                       "only_the_doc": _only_edited("docs/PERSIST.md", r["calls"]), "no_leftovers": _no_leftovers()}},
}


def pick(names):
    """Test names or group names -> test names, in bench order."""
    want = set()
    for n in names:
        want |= {t for t, spec in TESTS.items() if n in (t, spec["group"], "all")}
    return [t for t in TESTS if t in want]


# ---------- before a bench: is the app running the code on disk, and do the app's own tests pass on this PC? ----------
CODE = ("core", "web", "tasks")
SELF = ("core", "web", "tests", "tasks", "tools", "static", "catalog", "main.py")


def newest_code() -> tuple[float, str]:
    """(time, file) of the newest .py file of the app."""
    best = (0.0, "")
    for folder in CODE:
        for p in (BASE / folder).rglob("*.py"):
            if "__pycache__" not in p.parts and p.stat().st_mtime > best[0]:
                best = (p.stat().st_mtime, str(p.relative_to(BASE)))
    return best


def stale(started: float) -> str:
    """Why the bench must not start (the code changed after the app started: 12-19 a whole bench ran old code), or ""."""
    when, name = newest_code()
    if when > started + 2:
        return (f"The app's code changed after the app started ({name} at {time.strftime('%H:%M', time.localtime(when))}, app started "
                f"{time.strftime('%H:%M', time.localtime(started))}). Restart the app, load the model, then start the bench.")
    return ""


def selftest(out: Path) -> str:
    """The app's own tests, with this PC's Python, on a copy of the code (never the live settings or memory). Writes
    selftest.txt in the bench folder; returns its last lines ("Ran 565 tests ... OK")."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "ai-agent"
        (root / "ai-base").mkdir(parents=True)
        for name in ("agent_memory", "docs", "AGENTS.md"):
            src = BASE.parent / name
            if src.is_dir():
                shutil.copytree(src, root / name, ignore=shutil.ignore_patterns("__pycache__"))
            elif src.is_file():
                shutil.copy2(src, root / name)
        for name in SELF:
            src = BASE / name
            if src.is_dir():
                shutil.copytree(src, root / "ai-base" / name, ignore=shutil.ignore_patterns("__pycache__"))
            elif src.is_file():
                shutil.copy2(src, root / "ai-base" / name)
        try:
            done = subprocess.run([PY, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=root / "ai-base",
                                  capture_output=True, text=True, timeout=1800, creationflags=QUIET)
            text = done.stdout + done.stderr
        except subprocess.TimeoutExpired:
            text = "The app's own tests took over 30 minutes and were stopped."
    (out / "selftest.txt").write_text(text, encoding="utf-8")
    ends = [l.strip() for l in text.splitlines() if l.startswith(("Ran ", "OK", "FAILED", "The app's own tests"))]
    return " ".join(ends[-2:]) or "no result"


# ---------- talking to the app (terminal use only; the Bench tab runs inside the app) ----------
_TOKEN = {}


def token(port):
    """Every /api call needs the app's per-run token; its own page holds it."""
    if port not in _TOKEN:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as r:
            page = r.read().decode("utf-8", "replace")
        hit = re.search(r'<meta name="token" content="([^"]+)"', page)
        _TOKEN[port] = hit.group(1) if hit else ""
    return _TOKEN[port]


def post(port, path, body, timeout=30):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "X-Token": token(port)})
    return urllib.request.urlopen(req, timeout=timeout)


def ready(port):
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/state", headers={"X-Token": token(port)})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r).get("server", {}).get("state") == "ready"
    except OSError as exc:
        print(f"(the app did not answer: {exc})")
        return False


def reset(mode):
    subprocess.run([PY_FOR_RESET, str(RESET), mode], check=True, capture_output=True, creationflags=QUIET)


def score(test, mode, rnd, chat_id, text, late, t0, out):
    """Reads a finished run, checks it, adds its row to results.jsonl. Returns the row."""
    time.sleep(2)
    run = read_run(chat_id)
    run["answer"] = run["answer"] or text
    try:
        checks = TESTS[test]["checks"](run)
    except Exception as exc:
        checks = {"scored": False}
        print(f"   could not score: {exc}")
    flags = problems(run)
    row = {"round": rnd, "test": test, "mode": mode, "chat": chat_id, "minutes": round((time.time() - t0) / 60, 1),
           "timed_out": late, "checks": checks, "numbers": run["numbers"], "flags": flags,
           "report": f"runs/{test}-{mode}-r{rnd}.md",
           "steps": [f"{s['kind']}:{s['status']}:{s['sure']}" for s in run["steps"]], "answer_start": run["answer"][:400]}
    try:
        (out / "runs").mkdir(exist_ok=True)
        (out / row["report"]).write_text(timeline(run, row), encoding="utf-8")
    except Exception as exc:                          # a report that cannot be written must not lose the score
        print(f"   could not write the run report: {exc}")
    with (out / "results.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    rows = [json.loads(l) for l in (out / "results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    (out / "summary.md").write_text(summary(rows, out), encoding="utf-8")
    return row


def set_driver(on: bool):
    path = BASE / "config" / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    agent = dict(data.get("agent") or {})
    agent["plan.driver"] = on
    data["agent"] = agent
    tmp = path.with_suffix(".bench")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


OUTSIDE = ("file.outside.read", "file.outside.change", "file.outside.delete")
# a bench run must not learn from or remember earlier runs (12-19: rails runs read "memory #138" = the answer of an earlier run)
CLEAN = {"plan.memories": 0, "memory.new": 0, "learn.on": False, "sheet.make": "off"}
LOCKED = OUTSIDE + tuple(CLEAN)


def _edit_settings(change) -> None:
    path = BASE / "config" / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    tmp = path.with_suffix(".bench")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def lock_in() -> None:
    """During a bench run the model may use the playground only: no reading the bench's own files (hidden tests, the list of planted
    bugs). 12-19: 8 runs read tasks/bench_hard.py or reset_playground.py. The old values are kept in settings.json itself
    ("bench_lock"), so unlock() puts them back even after a crash (the next bench start calls it first)."""
    unlock()

    def change(d):
        agent = dict(d.get("agent") or {})
        d["bench_lock"] = {"top": {k: d[k] for k in ("folders", "any_folder") if k in d},
                           "agent": {k: agent[k] for k in LOCKED if k in agent}}
        d["folders"], d["any_folder"] = [str(PLAY)], False
        agent.update({k: "no" for k in OUTSIDE})
        agent.update(CLEAN)
        d["agent"] = agent
    _edit_settings(change)


def unlock() -> None:
    def change(d):
        lock = d.pop("bench_lock", None)
        if not isinstance(lock, dict):
            return
        for k in ("folders", "any_folder"):
            d.pop(k, None)
        d.update(lock.get("top") or {})
        agent = dict(d.get("agent") or {})
        for k in LOCKED:
            agent.pop(k, None)
        agent.update(lock.get("agent") or {})
        d["agent"] = agent
    _edit_settings(change)


def driver_now() -> bool:
    try:
        return (json.loads((BASE / "config" / "settings.json").read_text(encoding="utf-8")).get("agent") or {}).get("plan.driver") is True
    except (OSError, ValueError):
        return False


def chat(port, chat_id, message, minutes):
    """Sends the message and reads the reply until it ends or the time is up. Returns (text, events, timed_out)."""
    text, events, end = [], 0, time.time() + minutes * 60
    try:
        with post(port, "/api/chat", {"messages": [{"role": "user", "content": message}], "chat": chat_id}, timeout=minutes * 60) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data: "):
                    continue
                events += 1
                try:
                    ev = json.loads(line[6:])
                except ValueError:
                    continue
                if ev.get("type") == "content":
                    text.append(ev.get("text", ""))
                if time.time() > end:
                    try:
                        post(port, "/api/chat/note", {"chat": chat_id, "text": "stop"}).close()
                    except OSError:
                        pass
                    return "".join(text), events, True
    except OSError as exc:
        return "".join(text) + f"\n[bench: connection ended: {exc}]", events, time.time() > end
    return "".join(text), events, False


# ---------- reading a finished run ----------
def read_run(chat_id):
    db = sqlite3.connect(f"file:{BASE / 'config' / 'memory.db'}?mode=ro", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    calls = [dict(r) for r in db.execute("SELECT * FROM wp_calls WHERE chat=? ORDER BY number", (chat_id,))]
    goal = calls[0]["goal_id"] if calls else None
    steps = [dict(r) for r in db.execute("SELECT t.title, t.status, s.kind, s.sure, s.by_app FROM tasks t JOIN wp_steps s ON s.task_id=t.id "
                                         "WHERE t.goal_id=? ORDER BY t.priority DESC, t.id", (goal,))] if goal else []
    db.close()
    hist = []
    try:
        hist = json.loads((BASE / "config" / "transcripts" / f"{chat_id}.json").read_text(encoding="utf-8")).get("history", [])
    except (OSError, ValueError):
        pass
    tools = [str(m.get("content") or "") for m in hist if m.get("role") == "tool"]
    asked = [tc["function"]["name"] for m in hist if m.get("role") == "assistant" for tc in (m.get("tool_calls") or [])]
    answer = next((str(m.get("content") or "") for m in reversed(hist) if m.get("role") == "assistant" and not m.get("tool_calls")), "")
    prompts = sorted((BASE / "config" / "prompts" / chat_id).glob("*.json")) if (BASE / "config" / "prompts" / chat_id).is_dir() else []
    biggest = max((p.stat().st_size for p in prompts), default=0) // 4
    return {"calls": calls, "steps": steps, "answer": answer, "hist": hist, "chat": chat_id,
            "numbers": {"tool_calls": len(tools), "refused": sum(1 for t in tools if re.search(r": NOT RUN\]|^Not run:", t[:200], re.M)),
                        "repeats": sum(1 for t in tools if "(Not run again" in t[:300]),
                        "plan_changes": asked.count("change_plan"), "stuck": asked.count("stuck"),
                        "steps": len(steps), "steps_unverified": sum(1 for s in steps if s["sure"] == "unverified"),
                        "model_turns": sum(1 for m in hist if m.get("role") == "assistant"), "prompt_tokens_max": biggest}}


# ---------- what went wrong in a run (found by code, so nothing depends on someone reading every transcript) ----------
def _paths(args: str) -> list[str]:
    """Windows paths in a tool call's arguments (and in a command line)."""
    try:
        data = json.loads(args or "{}")
    except ValueError:
        data = {"text": args}
    texts = [str(v) for v in (data.values() if isinstance(data, dict) else [data])]
    return [re.sub(r"\\+", lambda _m: "\\", p.rstrip(".,;):")) for t in texts for p in re.findall(r"[A-Za-z]:\\[^\s\"'|<>]*", t)]


def _calls(hist):
    """[(turn, name, args text, answer text)] in order."""
    out, answers, turn = [], {m.get("tool_call_id"): str(m.get("content") or "") for m in hist if m.get("role") == "tool"}, 0
    for m in hist:
        if m.get("role") == "assistant":
            turn += 1
            for tc in m.get("tool_calls") or []:
                out.append((turn, tc["function"]["name"], tc["function"]["arguments"] or "", answers.get(tc.get("id"), "")))
    return out


def problems(run) -> dict:
    """Flags for one run. Each is a count (0 = fine) or a short list; the summary adds them up per test and way."""
    hist, calls = run.get("hist") or [], _calls(run.get("hist") or [])
    play = str(PLAY).lower().rstrip("\\/")
    outside = sorted({p for _, name, args, _a in calls if name != "project_command" for p in _paths(args)
                      if not (p.lower() == play or p.lower().startswith(play + "\\")) and "python3152" not in p.lower()})
    seen: dict[str, int] = {}
    for _, name, args, _a in calls:
        seen[f"{name} {args}"] = seen.get(f"{name} {args}", 0) + 1
    refusals = [a for _, _n, _g, a in calls if re.search(r": NOT RUN\]|^Not run:", a[:200], re.M)]
    by_step: dict = {}
    for c in run.get("calls") or []:
        by_step[c["task_id"]] = by_step.get(c["task_id"], 0) + 1
    try:
        from core import thinking
        thought = thinking.read(BASE, run.get("chat", ""))
    except Exception:
        thought = {}
    return {"outside_reads": outside[:8],
            "same_call_3x": sum(1 for n in seen.values() if n >= 3),
            "refusals": len(refusals),
            "refusal_kinds": sorted({re.sub(r"\d+", "N", r.split("\n")[1] if "\n" in r else r)[:90] for r in refusals})[:6],
            "long_step": max(by_step.values(), default=0) if max(by_step.values(), default=0) > 12 else 0,
            "app_stopped_it": bool(re.match(r"\s*I stopped", run.get("answer") or "")),
            "no_thinking_saved": not thought}


def _note(path) -> str:
    """The app's note in one saved prompt (config/prompts/<chat>/NNN.json): what the model was told this turn."""
    try:
        msgs = json.loads(path.read_text(encoding="utf-8")).get("messages") or []
    except (OSError, ValueError):
        return ""
    return next((str(m.get("content") or "") for m in reversed(msgs) if str(m.get("content") or "").startswith("[app note]")), "")


def timeline(run, row) -> str:
    """One run as something to read: per model turn, its thinking, what it said, what it called and what the app answered."""
    try:
        from core import thinking
        thought = thinking.read(BASE, run.get("chat", ""))
    except Exception:
        thought = {}
    out = [f"# {row['test']} / {row['mode']} / round {row['round']}  (chat {row['chat']}, {row['minutes']} min)", "",
           "Checks: " + ", ".join(f"{k} {'OK' if v else 'FAILED'}" for k, v in row["checks"].items()),
           "Flags: " + ", ".join(f"{k}={v}" for k, v in row["flags"].items() if v), "",
           "Steps: " + " -> ".join(row.get("steps") or []), ""]
    hist, turn = run.get("hist") or [], 0
    answers = {m.get("tool_call_id"): str(m.get("content") or "") for m in hist if m.get("role") == "tool"}
    folder = BASE / "config" / "prompts" / str(run.get("chat", ""))
    sent = sorted(folder.glob("*.json")) if folder.is_dir() else []
    shown: list[str] = []
    for m in hist:
        role = m.get("role")
        if role == "user":
            out += [f"## USER / APP NOTE", str(m.get("content") or "")[:3000], ""]
        elif role == "assistant":
            turn += 1
            out.append(f"## Turn {turn}")
            note = _note(sent[turn - 1]) if turn - 1 < len(sent) else ""
            if note:
                new = [l for l in note.splitlines() if l.strip() and l not in shown]
                shown = note.splitlines()
                if new:
                    out += ["APP NOTE (new lines the model was shown this turn):", *new[:40], ""]
            if thought.get(turn):
                out += ["THINKING:", thought[turn][:6000], ""]
            if str(m.get("content") or "").strip():
                out += ["SAYS: " + str(m.get("content")).strip()[:3000], ""]
            for tc in m.get("tool_calls") or []:
                out.append(f"CALL {tc['function']['name']}: {tc['function']['arguments'][:600]}")
                out.append("  -> " + answers.get(tc.get("id"), "")[:900].replace("\n", "\n     "))
            out.append("")
    return "\n".join(out)


# ---------- the summary ----------
def summary(rows, folder: Path | None = None):
    out = ["# Bench summary", "", f"{len(rows)} runs. Updated {time.strftime('%Y-%m-%d %H:%M')}.", ""]
    st = folder / "selftest.txt" if folder else None
    if st and st.is_file():
        ends = [l.strip() for l in st.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith(("Ran ", "OK", "FAILED"))]
        out += [f"App's own tests on this PC: {' '.join(ends[-2:]) or 'no result'} (selftest.txt)", ""]
    for test in TESTS:
        for mode in ("rails", "driver"):
            mine = [r for r in rows if r["test"] == test and r["mode"] == mode]
            if not mine:
                continue
            checks = sorted({k for r in mine for k in r["checks"]})
            avg = lambda k: sum(r["numbers"].get(k, 0) for r in mine) / len(mine)
            out.append(f"## {test} / {mode}: {len(mine)} runs, all checks passed in {sum(1 for r in mine if all(r['checks'].values()))}")
            out.append("| " + " | ".join(checks) + " | minutes | turns | tool calls | refused | repeats | plan changes | stuck | prompt max |")
            out.append("|" + "---|" * (len(checks) + 8))
            out.append("| " + " | ".join(f"{sum(1 for r in mine if r['checks'].get(c))}/{len(mine)}" for c in checks)
                       + f" | {sum(r['minutes'] for r in mine) / len(mine):.1f} | {avg('model_turns'):.0f} | {avg('tool_calls'):.0f} | {avg('refused'):.1f} | "
                         f"{avg('repeats'):.1f} | {avg('plan_changes'):.1f} | {avg('stuck'):.1f} | {avg('prompt_tokens_max'):.0f} |")
            flagged = [(r.get("report", ""), k) for r in mine for k, v in (r.get("flags") or {}).items() if v]
            if flagged:
                out.append("Flags: " + "; ".join(f"{k} ({rep})" for rep, k in flagged))
            timeouts = sum(1 for r in mine if r["timed_out"])
            if timeouts:
                out.append(f"Timed out: {timeouts}")
            out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--tests", default="all")
    ap.add_argument("--mode", default="both", choices=["rails", "driver", "both"])
    ap.add_argument("--minutes", type=float, default=40)
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    tests = pick([t.strip() for t in a.tests.split(",")])
    modes = ["rails", "driver"] if a.mode == "both" else [a.mode]
    if not ready(a.port):
        sys.exit(f"The app is not answering on port {a.port}, or no model is loaded. Start the app and load the model first.")
    out = BASE / "logs" / "bench" / time.strftime("%Y-%m-%d_%H%M")
    out.mkdir(parents=True, exist_ok=True)
    was, rows = driver_now(), []
    print(f"Bench: {a.runs} rounds x {len(tests)} tests x {len(modes)} modes. Results in {out}")
    print("The app's own tests on this PC (a few minutes) ...", flush=True)
    print("   " + selftest(out), flush=True)
    lock_in()
    try:
        for rnd in range(1, a.runs + 1):
            for test in tests:
                for mode in modes:
                    spec = TESTS[test]
                    reset(spec["start"])
                    set_driver(mode == "driver")
                    chat_id = str(int(time.time() * 1000))
                    print(f"[{time.strftime('%H:%M')}] round {rnd} {test} {mode} (chat {chat_id}) ...", flush=True)
                    t0 = time.time()
                    text, events, late = chat(a.port, chat_id, spec["message"], a.minutes)
                    row = score(test, mode, rnd, chat_id, text, late, t0, out)
                    rows.append(row)
                    print(f"   {row['minutes']} min, checks {sum(row['checks'].values())}/{len(row['checks'])}, refused {row['numbers']['refused']}", flush=True)
    finally:
        set_driver(was)
        unlock()
    print(f"Done. Summary: {out / 'summary.md'}")


if __name__ == "__main__":
    main()
