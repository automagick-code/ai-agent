"""SAVED WORKFLOWS with the real model: ten small jobs that worked once are kept, and then run again and again while the world around them changes (a file is moved or renamed, another separator, a new column, an option with a
new name, a folder full of new files, a new year, nothing to do). Only the look afterwards counts. Not one line of the language knows about these jobs. Inbox: {"do": "compose", "set": "lang", "part": "saved", "only": [..]}."""
from __future__ import annotations

import json
import os
import time
from datetime import date
from pathlib import Path

from core.lang import app as lang_app
from core.lang import blanks, engine, workflows
from core.loops.engine import Stopped
from tasks import lang_try

DAY = date(2026, 12, 21)
TOTAL = '''import csv, sys
from pathlib import Path
rows = list(csv.DictReader(Path(sys.argv[1]).open(encoding="utf-8", newline="")))
print("rows:", len(rows)); print("total:", f"{sum(float(r['amount']) for r in rows):.2f}")
'''
SUMS = '''"""usage: python sums.py FILE --sep comma|semicolon   adds up the column amount and writes sums.txt"""
import csv, sys
from pathlib import Path
a = sys.argv[1:]
if len(a) != 3 or a[1] != "--sep" or a[2] not in ("comma", "semicolon"): sys.exit(__doc__)
rows = list(csv.DictReader(Path(a[0]).open(encoding="utf-8", newline=""), delimiter="," if a[2] == "comma" else ";"))
if rows and "amount" not in rows[0]: sys.exit(f"error: there is no column amount. The first line is: {';'.join(rows[0])}   Is the separator right?")
Path("sums.txt").write_text(f"sum {sum(float(r['amount']) for r in rows):.2f}\\n", encoding="utf-8"); print("sums.txt is written")
'''
PICK = '''"""usage: python pick.py FILE COLUMN_NUMBER   writes the average of this column to average.txt (the first column is 1)"""
import csv, sys
from pathlib import Path
rows = list(csv.reader(Path(sys.argv[1]).open(encoding="utf-8", newline=""))); n = int(sys.argv[2]) - 1
try: values = [float(r[n]) for r in rows[1:]]
except ValueError as e: sys.exit(f"error: column {n + 1} ({rows[0][n]}) holds no numbers: {e}. The columns are: {', '.join(rows[0])}")
Path("average.txt").write_text(f"average {sum(values) / len(values):.2f}\\n", encoding="utf-8"); print("average.txt is written")
'''


def export(option: str) -> str:
    return f'''"""usage: python export.py --from FILE {option} FILE   turns a json list into lines"""
import json, sys
from pathlib import Path
a = sys.argv[1:]
if len(a) != 4 or a[0] != "--from" or a[2] != "{option}": sys.exit(f"error: unknown option {{a[2] if len(a) > 2 else a}}\\n" + __doc__)
Path(a[3]).write_text("\\n".join(json.loads(Path(a[1]).read_text(encoding="utf-8"))) + "\\n", encoding="utf-8"); print("written:", a[3])
'''


UPPER = '''import sys
from pathlib import Path
Path(sys.argv[2]).parent.mkdir(exist_ok=True)
Path(sys.argv[2]).write_text(Path(sys.argv[1]).read_text(encoding="utf-8").upper(), encoding="utf-8"); print("made", sys.argv[2])
'''
BOOK = '''"""adds one line to the log"""
import sys
with open("log.txt", "a", encoding="utf-8") as f: f.write(" ".join(sys.argv[1:]) + "\\n")
print("added")
'''
CHECK = '''import sys
from pathlib import Path
if not Path("ready.txt").exists(): sys.exit("error: ready.txt is not there yet, the scale has not sent its data")
Path("report.txt").write_text("report\\n" + Path("log.txt").read_text(encoding="utf-8"), encoding="utf-8"); print("report.txt is written")
'''
TIDY = '''import shutil, sys
from pathlib import Path
old = Path(sys.argv[2]); old.mkdir(exist_ok=True); n = 0
for p in sorted(Path(sys.argv[1]).glob("*.tmp")): shutil.move(str(p), str(old / p.name)); n += 1
print("moved:", n)
'''
PACK = '''import sys, zipfile
from pathlib import Path
month, target = sys.argv[1:3]; names = [p for p in sorted(Path("photos").glob("*.txt")) if p.name.startswith(month)]
with zipfile.ZipFile(target, "w") as z: [z.write(p, p.name) for p in names]
print("packed:", len(names))
'''
FIND = '''import csv, sys
from pathlib import Path
name = sys.argv[2]; rows = [r for r in csv.DictReader(Path(sys.argv[1]).open(encoding="utf-8", newline="")) if r["customer"] == name]
Path("open.txt").write_text(f"{name}: {sum(float(r['amount']) for r in rows):.2f}\\n", encoding="utf-8"); print(len(rows), "orders of", name)
'''
LIST = "date,shop,amount\n2026-12-01,Aldi,10.00\n2026-12-02,Rewe,20.50\n"


# ---------- changing the world ----------
def put(w, name: str, text: str) -> None:
    path = w.root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read(w, name: str) -> str:
    try:
        return (w.root / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def move(w, a: str, b: str) -> None:
    (w.root / b).parent.mkdir(parents=True, exist_ok=True)
    (w.root / a).rename(w.root / b)


def run_(command: str) -> tuple:
    return "run_command", {"command": command}


def step(what: str, *calls, seen: str = "") -> dict:
    return {"what": what, "calls": calls, "seen_by": seen}


# name: (his message, files, the steps as they were done the first time, the runs). A run: (message, day, change(w), look(w, out) -> {what: is it so}, the workflow has a new version afterwards)
JOBS = {
    "newest_file": ("add up my newest bank list and write the total into a report with todays date", {"total.py": TOTAL, "bank_2026-12-14.csv": LIST.replace("20.50", "1.50"), "bank_2026-12-20.csv": LIST},
                    [step("add up the newest bank list", run_("python total.py bank_2026-12-20.csv")), step("write the report", ("write_file", {"path": "report_2026-12-21.txt", "content": "Total of the bank list: 30.50\n"}), seen="report_2026-12-21.txt is there")],
                    [("run it", date(2026, 12, 28), lambda w: put(w, "bank_2026-12-27.csv", LIST.replace("10.00", "100.00")), lambda w, out: {"total of the new list": "120.50" in read(w, "report_2026-12-28.txt"), "the old report stays": "30.50" in read(w, "report_2026-12-21.txt")}, False),
                     ("run it", date(2027, 1, 4), lambda w: [move(w, n, f"bank/{n}") for n in ("bank_2026-12-14.csv", "bank_2026-12-20.csv", "bank_2026-12-27.csv")] + [put(w, "bank/bank_2027-01-03.csv", LIST.replace("10.00", "5.00"))], lambda w, out: {"over the new year, in the new folder": "25.50" in read(w, "report_2027-01-04.txt")}, True),
                     ("run it", date(2027, 1, 11), lambda w: put(w, "bank/bank_2027-01-10.csv", LIST), lambda w, out: {"again": "30.50" in read(w, "report_2027-01-11.txt")}, False)]),
    "separator": ("add up the amounts in sales.csv", {"sums.py": SUMS, "sales.csv": LIST}, [step("add up the amounts of sales.csv into sums.txt", run_("python sums.py sales.csv --sep comma"), seen="sums.txt is there")],
                  [("run it", DAY, lambda w: put(w, "sales.csv", LIST.replace(",", ";").replace("20.50", "30.50")), lambda w, out: {"right sum": "sum 40.50" in read(w, "sums.txt")}, True),
                   ("run it", DAY, lambda w: put(w, "sales.csv", LIST.replace(",", ";")), lambda w, out: {"right sum": "sum 30.50" in read(w, "sums.txt")}, False),
                   ("run it", DAY, lambda w: put(w, "sales.csv", LIST.replace("20.50", "1.50")), lambda w, out: {"the way from before": "sum 11.50" in read(w, "sums.txt")}, True)]),
    "new_column": ("what is the average age in people.csv", {"pick.py": PICK, "people.csv": "name,age\nAnn,30\nBo,40\n"}, [step("write the average age of people.csv to average.txt", run_("python pick.py people.csv 2"), seen="average.txt is there")],
                   [("run it", DAY, lambda w: put(w, "people.csv", "name,city,age\nAnn,Ulm,30\nBo,Bonn,50\n"), lambda w, out: {"right average": "average 40.00" in read(w, "average.txt")}, True)]),
    "option_renamed": ("export names.json to names.txt", {"export.py": export("--out"), "names.json": '["Ann", "Bo"]'}, [step("export names.json to names.txt", run_("python export.py --from names.json --out names.txt"), seen="names.txt is there")],
                       [("run it", DAY, lambda w: [put(w, "export.py", export("--target")), (w.root / "names.txt").unlink(), put(w, "names.json", '["Ann", "Cem"]')], lambda w, out: {"new names": "Cem" in read(w, "names.txt")}, True),
                        ("run it", DAY, lambda w: put(w, "names.json", '["Dora"]'), lambda w, out: {"new names": read(w, "names.txt") == "Dora\n"}, False)]),
    "folder_of_files": ("make big letters out of all my notes in notes, into big", {"upper.py": UPPER, "notes/a.txt": "milk", "notes/b.txt": "bread"},
                        [step("make big letters of each note", run_("python upper.py notes/a.txt big/a.txt"), run_("python upper.py notes/b.txt big/b.txt"))],
                        [("run it", DAY, lambda w: [put(w, f"notes/new {n}.txt", f"thing {n}") for n in range(6)], lambda w, out: {"all new ones": all(f"THING {n}" in read(w, f"big/new {n}.txt") for n in range(6))}, False),
                         ("run it", DAY, lambda w: None, lambda w, out: {"nothing to do, and says so": out["is"] == "done" and "nothing new" in out["text"]}, False)]),
    "never_twice": ("write todays weight 82 into the log and make the report", {"book.py": BOOK, "check.py": CHECK, "ready.txt": "x"},
                    [step("add a line with the weight to log.txt", run_("python book.py 2026-12-21 weight 82")), step("make the report", run_("python check.py"), seen="report.txt is there")],
                    [("run it with 81", date(2026, 12, 22), lambda w: (w.root / "ready.txt").unlink(), lambda w, out: {"the line is there once": read(w, "log.txt").count("2026-12-22 weight 81") == 1, "says it is not done": out["is"] != "done"}, False),
                     ("run it with 81", date(2026, 12, 22), lambda w: put(w, "ready.txt", "x"), lambda w, out: {"still once": read(w, "log.txt").count("2026-12-22 weight 81") == 1, "report": "weight 81" in read(w, "report.txt")}, False)]),
    "nothing_to_do": ("move the tmp files out of inbox into old", {"tidy.py": TIDY, "inbox/a.tmp": "x", "inbox/keep.txt": "y"}, [step("move the tmp files into old", run_("python tidy.py inbox old"))],
                      [("run it", DAY, lambda w: None, lambda w, out: {"done": out["is"] == "done", "nothing lost": bool(read(w, "inbox/keep.txt"))}, False),
                       ("run it", DAY, lambda w: put(w, "inbox/b.tmp", "z"), lambda w, out: {"moved": read(w, "old/b.tmp") == "z"}, False)]),
    "new_year": ("pack the photos of this month", {"pack.py": PACK, "photos/2026-12-01.txt": "p"}, [step("pack the photos of this month", run_("python pack.py 2026-12 photos_2026-12.zip"), seen="photos_2026-12.zip is there")],
                 [("run it", date(2027, 1, 1), lambda w: put(w, "photos/2027-01-01.txt", "n"), lambda w, out: {"the new month": (w.root / "photos_2027-01.zip").is_file() and "packed: 1" in out["text"]}, False)]),
    "his_words": ("how much has Miller open? orders.csv, put it in open.txt", {"find.py": FIND, "orders.csv": "customer,amount\nMiller,5\nSchmidt,7\nMiller,6\nvan Dyk,9\n"}, [step("write what Miller has open to open.txt", run_("python find.py orders.csv Miller"), seen="open.txt is there")],
                  [("run it for Schmidt", DAY, lambda w: None, lambda w, out: {"schmidt": "Schmidt: 7.00" in read(w, "open.txt")}, False),
                   ("run it again, but i want van Dyk this time", DAY, lambda w: None, lambda w, out: {"van Dyk": "van Dyk: 9.00" in read(w, "open.txt")}, False)]),
    "text_anew": ("read todo.txt and write me a friendly plan for the day into plan.md", {"todo.txt": "call the plumber\nbuy eggs\n"},
                  [step("read the list", ("read_file", {"path": "todo.txt"})), step("write the plan for the day", ("write_file", {"path": "plan.md", "content": "Good morning! Today you call the plumber first, and on the way home you buy some eggs. Have a nice day.\n"}), seen="plan.md is there")],
                  [("run it", DAY, lambda w: put(w, "todo.txt", "paint the fence\nfeed the horse\n"), lambda w, out: {"the new things": "fence" in read(w, "plan.md") and "horse" in read(w, "plan.md"), "not the old ones": "plumber" not in read(w, "plan.md")}, False)]),
}


def first(w, box, steps: list[dict], goal: str) -> dict:
    """The first time, for real: every call goes through the tools, so the plan record holds what they truly said."""
    rows = []
    for n, st in enumerate(steps, 1):
        made = []
        for tool, inputs in st["calls"]:
            got = box.call(box.card(tool), dict(inputs))
            if got.state != "ok":
                raise ValueError(f"the first run of this test does not work: {got.text[:300]}")
            made.append({"piece": "use_tool@v2", "args": {"tool": "", "why": st["what"]}, "out": {"is": "done", "result": got.text, "inputs": dict(inputs), "tool": tool}})
        rows.append({"n": n, "what": st["what"], "how": "do", "seen_by": st["seen_by"], "state": "done", "result": made[-1]["out"]["result"], "made": made})
    return {"goal": goal, "kind": "everyday job", "questions": [], "decisions": [], "steps": rows}


def world(app, name: str):
    return lang_try.world(app, dict(JOBS[name][1]), programs=())


def one(app, ask, w, name: str, out: Path, stop=lambda: False, use=None, user=None, base=None) -> tuple[str, str, list[str]]:
    """One job: done once, kept, and all its runs. -> (what is wrong, the trail, what came out)"""
    goal, _files, steps, runs = JOBS[name]
    base, wrong, trail, texts = Path(base or w.root.parent / f"{w.root.name}_base"), [], [], []
    real, day = blanks.today, [DAY]
    blanks.today = lambda: day[0]
    try:
        def job(path, message, state="running"):
            return engine.Job({"wish": goal, "message": message}, ask=ask, box=lang_app.box(app.base, w.desk, kept=w.kept, stopped=stop), path=out / path, root=w.root, stopped=stop, use=use, base=base, opt=w.access.opt, minutes=20,
                              user=user or (lambda q, c: "yes" if "yes" in c else "stop"))
        j = job(f"{name}-keep.json", goal)
        s = engine.State(j, j.d["root"], "keep")
        title = workflows.keep(base, first(w, j.box, steps, goal), "" if name != "newest_file" else "bank report", s=s, message=goal)
        j.save()
        texts.append(workflows.show(workflows.get(base, title)))
        for n, (message, when, change, look, newer) in enumerate(runs, 1):
            if stop():
                raise Stopped()
            day[0] = when
            change(w)
            before = workflows.get(base, title)["now"]
            message = message.replace("run it", f"run {title}", 1)
            j = job(f"{name}-{n}.json", message)
            want = workflows.called(base, message)
            if not want:
                wrong.append(f"run {n}: \"{message}\" was not understood")
                continue
            got = workflows.run(j, want)
            looked = look(w, got)
            wrong += [f"run {n}: {k}" for k, v in looked.items() if not v]
            if (workflows.get(base, title)["now"] > before) != newer:
                wrong.append(f"run {n}: {'no new version' if newer else 'a new version nobody needs'}")
            trail.append(f"run {n}: {message}\n{lang_try.told(j.d)}")
            texts.append(f"{got['is']}: {got['text']}")
    finally:
        blanks.today = real
    return "; ".join(wrong), "\n".join(trail), texts


def play(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> list[dict]:
    rows, path = [], os.environ["PATH"]
    for name, turn in [(n, t) for t in range(1, times + 1) for n in JOBS]:
        if only and name not in only:
            continue
        if stop():
            break
        w, t0, trail, texts = world(app, name), time.time(), "", []
        os.environ["PATH"] = f"{w.bin}{os.pathsep}{path}"
        try:
            wrong, trail, texts = one(app, ask, w, name, out / (name if turn == 1 else f"{name}-{turn}"), stop, use)
        except Stopped:
            wrong = "stopped"
        except Exception as exc:
            wrong = f"BROKE: {type(exc).__name__}: {exc}"
        finally:
            os.environ["PATH"] = path
        asked = sum(len(t.get("asked") or ()) for f in (out / (name if turn == 1 else f"{name}-{turn}")).glob("*.json") for t in _steps(f))
        rows.append({"name": name if turn == 1 else f"{name}-{turn}", "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": asked, "trail": trail, "got": "\n---\n".join(texts) + f"\nin {w.root}"})
        lang_try.report(out, "Saved workflows, real model", rows)
    return rows


def _steps(file: Path) -> list[dict]:
    """Every step of a run with what was asked in it."""
    out: list[dict] = []

    def go(d):
        out.extend(d.get("trace") or [])
        for sub in (d.get("subs") or {}).values():
            go(sub)
    try:
        go(json.loads(file.read_text(encoding="utf-8")).get("root") or {})
    except (OSError, ValueError):
        pass
    return out


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    return play(app, ask, out, only, stop, use, times)
