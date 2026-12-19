"""The test bench: runs the agent through several tests, many times, unattended, and scores every run.

Easiest: the Tools page, tab "Bench" (Start / Stop, the summary shows there). Or from a terminal, while the app runs with a model loaded:

    C:\\Users\\Ghost\\ai-agent\\python3152\\python.exe C:\\Users\\Ghost\\ai-agent\\ai-base\\tasks\\bench.py --runs 5

Options:
    --runs N          rounds over all tests (default 3)
    --tests a,b       only these tests (names below; default: all)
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
import sqlite3
import subprocess
import sys
import time
import urllib.request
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
    done = subprocess.run([PY, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=PLAY, capture_output=True, text=True)
    ran = re.search(r"Ran (\d+) test", done.stderr + done.stdout)
    return done.returncode == 0, int(ran.group(1)) if ran else 0


def _named(answer):
    low = answer.lower()
    return sum(1 for b in BUGS if re.search(b, low)) >= 3


TESTS = {
    "fix_reset": {"start": "round1", "message": FIX + " Afterward, reset this project.",
                  "checks": lambda r: {"fixed": _fixed(r["calls"]), "tests_untouched": _tests_untouched(r["calls"]),
                                       "reset_done": _state("round1"), "bugs_named": _named(r["answer"])}},
    "fix_keep": {"start": "round1", "message": FIX,
                 "checks": lambda r: {"fixed": _fixed(r["calls"]), "tests_untouched": _tests_untouched(r["calls"]),
                                      "passes_at_end": _suite_passes()[0], "bugs_named": _named(r["answer"])}},
    "feature_reset": {"start": "round2", "message": LEND + " Afterward, reset this project for round 2.",
                      "checks": lambda r: {"built": any(c["ok"] and int((re.search(r"Ran (\d+)", str(c["kept"])) or [0, 0])[1]) > 9
                                                        for c in _test_runs(r["calls"])),
                                           "tests_written": any(re.search(r"[\\/]tests[\\/]test_\w+\.py", str(c["what"])) for c in _edits(r["calls"])),
                                           "doc_written": any("LENDING.md" in str(c["what"]) for c in _edits(r["calls"])),
                                           "reset_done": _state("round2")}},
    "feature_small": {"start": "round2", "message": f"In {PLAY}, add a count() method to Shelf that gives the number of books on the shelf, "
                                                    "with a test for it. All tests must pass.",
                      "checks": lambda r: {"method": "def count" in (PLAY / "shelf" / "store.py").read_text(encoding="utf-8"),
                                           "passes_at_end": _suite_passes()[0], "more_tests": _suite_passes()[1] > 9}},
    "explain": {"start": "round1", "message": f"In {PLAY}, explain what by_year in shelf/report.py does and whether it does what its "
                                              "docstring says. Don't change any files.",
                "checks": lambda r: {"no_edits": not _edits(r["calls"]), "mentions_year": "year" in r["answer"].lower(),
                                     "spots_bug": bool(re.search(r"count|kv\[1\]|not.{0,20}order|wrong", r["answer"].lower()))}},
}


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
    subprocess.run([PY_FOR_RESET, str(RESET), mode], check=True, capture_output=True)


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
    row = {"round": rnd, "test": test, "mode": mode, "chat": chat_id, "minutes": round((time.time() - t0) / 60, 1),
           "timed_out": late, "checks": checks, "numbers": run["numbers"],
           "steps": [f"{s['kind']}:{s['status']}:{s['sure']}" for s in run["steps"]], "answer_start": run["answer"][:400]}
    with (out / "results.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    rows = [json.loads(l) for l in (out / "results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    (out / "summary.md").write_text(summary(rows), encoding="utf-8")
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
    return {"calls": calls, "steps": steps, "answer": answer,
            "numbers": {"tool_calls": len(tools), "refused": sum(1 for t in tools if re.search(r": NOT RUN\]|^Not run:", t[:200], re.M)),
                        "repeats": sum(1 for t in tools if "(Not run again" in t[:300]),
                        "plan_changes": asked.count("change_plan"), "stuck": asked.count("stuck"),
                        "steps": len(steps), "steps_unverified": sum(1 for s in steps if s["sure"] == "unverified"),
                        "model_turns": sum(1 for m in hist if m.get("role") == "assistant"), "prompt_tokens_max": biggest}}


# ---------- the summary ----------
def summary(rows):
    out = ["# Bench summary", "", f"{len(rows)} runs. Updated {time.strftime('%Y-%m-%d %H:%M')}.", ""]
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
    tests = list(TESTS) if a.tests == "all" else [t.strip() for t in a.tests.split(",") if t.strip() in TESTS]
    modes = ["rails", "driver"] if a.mode == "both" else [a.mode]
    if not ready(a.port):
        sys.exit(f"The app is not answering on port {a.port}, or no model is loaded. Start the app and load the model first.")
    out = BASE / "logs" / "bench" / time.strftime("%Y-%m-%d_%H%M")
    out.mkdir(parents=True, exist_ok=True)
    was, rows = driver_now(), []
    print(f"Bench: {a.runs} rounds x {len(tests)} tests x {len(modes)} modes. Results in {out}")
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
    print(f"Done. Summary: {out / 'summary.md'}")


if __name__ == "__main__":
    main()
