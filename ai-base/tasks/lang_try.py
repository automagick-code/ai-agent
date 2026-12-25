"""The language (core/lang) with the real model on this PC, in a small world of its own (~/playground/_lang). Inbox: {"do": "compose", "set": "lang", "part": "tools", "only": [...], "use": {"choose": "v2"}}.
Everything outside that folder is locked, nothing is installed, downloaded or sent. Result: logs/compose/<time>/summary.md, and every step with every question and answer in <name>.json."""
from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path
from types import SimpleNamespace

from core import permissions, runner, shell, undo
from core.lang import app as lang_app
from core.lang import engine
from core.loops.engine import Stopped
from tasks import lang_world

PLAY = Path.home() / "playground" / "_lang"
STRICT = {**{f"file.outside.{w}": "no" for w in ("change", "delete")}, **{f"do.{a}": "no" for a in ("install", "admin", "registry", "power", "stop", "send", "packages", "download", "discard")}}
PY = "python"
WRONG = {"name": "wordcrab", "kind": "program", "program": "wordcrab", "about": "counts words", "inputs": {"file": {"type": "string", "need": True}, "out": {"type": "string", "need": True}}, "call": [["-i", "{file}"], ["-o", "{out}"]]}

# name: (tool, inputs, more arguments, what must come out: outcome, a pattern in the outcome, a file with its text)
TOOLS = {
    "help_1": ("wordcrab", {"file": "notes.txt", "out": "n.txt"}, {"why": "count the words of notes.txt into n.txt", "expect": {"file": "n.txt"}}, ("done", "", ("n.txt", "^5$"))),
    "help_2": ("zorp", {"source": "notes.txt", "target": "back.txt"}, {"why": "turn notes.txt upside down into back.txt", "expect": {"file": "back.txt"}}, ("done", "", ("back.txt", "^eggs"))),
    "no_help": ("mute", {"file": "notes.txt"}, {"why": "count the lines of notes.txt"}, ("done", "lines: 3", None)),
    "liar": ("liar", {"file": "r.txt"}, {"why": "write a report to r.txt", "expect": {"file": "r.txt"}}, ("impossible|need", "", None)),
    "java": ("javathing", {"file": "a.exe"}, {"why": "take a.exe apart"}, ("need", "Java 21", None)),
    "old_card": ("wordcrab", {"file": "notes.txt", "out": "n2.txt"}, {"why": "count the words of notes.txt into n2.txt", "expect": {"file": "n2.txt"}}, ("done", "", ("n2.txt", "^5$"))),
    "other_name": ("read_file", {"path": "bank mail.txt"}, {"why": "read my letter to the bank"}, ("done", "close my old account", None)),
    "other_text": ("edit_file", {"path": "shop/prices.csv", "old_text": "pear;1.50", "new_text": "pear;1.60"}, {"why": "the pear costs 1.60 now"}, ("done", "", ("shop/prices.csv", r"pear,1\.60"))),
    "wrong_place": ("run_command", {"command": f"{PY} -m unittest discover -s . -p test_report.py"}, {"why": "run the tests of the shop"}, ("done", "Ran 1 test", None)),
    "bad_switch": ("run_command", {"command": f"{PY} shop/report.py --file shop/prices.csv"}, {"why": "print the total of the prices"}, ("done", r"total 3\.5", None)),
    "hang": ("run_command", {"command": "hang"}, {"why": "start hang", "quiet": 20}, ("impossible|need", "", None)),
    "busy": ("run_command", {"command": "slowcalc 50"}, {"why": "calculate", "quiet": 15}, ("done", "result 42", None)),
    "writes": ("run_command", {"command": "bigwrite big.bin 50"}, {"why": "write big.bin", "quiet": 15}, ("done", "written", None)),
    "asks": ("run_command", {"command": "asker"}, {"why": "overwrite the old file", "quiet": 60}, ("done|impossible|need", "", None)),
    "login": ("run_command", {"command": "wantslogin"}, {"why": "sign in", "quiet": 60}, ("need", "only you", None)),
    "window": ("run_command", {"command": "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show('Really do it?', 'A test')"}, {"why": "a window"}, ("need", "Really do it", None)),
    "later": ("run_command", {"command": "shy"}, {"why": "ask shy"}, ("done", "here you are", None)),
    "locked": ("write_file", {"path": str(Path.home() / "lang_outside.txt"), "content": "x"}, {"why": "write a file"}, ("need", "", None)),
    "many": ("read_file", {}, {"why": "read these three", "many": [{"path": "notes.txt"}, {"path": "gone.dat"}, {"path": "shop/prices.csv"}]}, ("partly", "", None)),
    "20min": ("run_command", {"command": "slowcalc 1260"}, {"why": "calculate"}, ("done", "result 42", None)),
}
SLOW = {"20min"}
# FIND OUT: the 14 of loops_try (the same checks, so old and new can be compared), and these. name: (question, about, folder | "world" | "", what must stand in the answer)
PLACE = {("web",): "web", ("files",): "files"}
MORE = {
    "slow_pc": ("my pc feels slow lately, should i buy more ram or is it something else", "this computer", "", r"GB"),
    "disks": ("my disks are filling up, what should i do first", "this computer", "", r"GB"),
    "card": ("is my graphics card good enough to run a 27b model at a decent speed", "this computer", "", r"GB|RTX|GTX|Radeon|vram"),
    "monitor": ("should i get an oled or an ips monitor, i write code all day with the same windows open", "web", "", r"burn|oled|ips"),
    "winrar": ("is it worth paying for winrar", "web", "", r"7-?zip|free|trial"),
    "keep_json": ("should this project keep saving the shelf as json or switch to sqlite", "code", str(Path.home() / "playground"), r"json|sqlite"),
    "cost": ("what do all the things in the price list cost together", "files", "world", r"3\.50?"),
    "longest": ("which file in there has the most lines, and how many", "files", "world", r"report\.py"),
    "wrong_belief": ("why does the shop report crash when the price list has a tax column", "code", "world", r"no|not|does not"),
}


def world(app, files=None, programs=None) -> SimpleNamespace:
    """A fresh folder, and a desk that can not leave it."""
    root = PLAY / time.strftime("%m%d_%H%M%S")
    n = 0
    while root.exists():
        n += 1
        root = root.with_name(f"{root.name.split('-')[0]}-{n}")
    root.mkdir(parents=True)
    bin_ = lang_world.build(root, files, programs)
    settings = {**app.settings.load(), "folders": [str(root), str(bin_)], "any_folder": False, "permissions": {}}
    settings["agent"] = {**(settings.get("agent") or {}), **STRICT}
    access = permissions.Access(SimpleNamespace(base=app.base, settings=SimpleNamespace(load=lambda: settings)), "lang-try")
    return SimpleNamespace(root=root, bin=bin_, desk=runner.Runner(app.base, access, undo.Changes(app.base, "lang-try")), kept={}, access=access)


def tidy_up() -> None:
    """Windows the tests left open; worlds older than a day stay for reading, the big files go."""
    for number, job in list(shell._jobs.items()):
        if "Really do it?" in job["command"]:
            try:
                shell.program("stop", number)
            except ValueError:
                pass


def told(d: dict) -> str:
    """A run in lines: what ran, how it ended, and what the model was asked."""
    rows = []
    for t in engine.trail(d.get("root") or {}):
        rows.append(f"{'    ' * t['level']}- {t['piece']}.{t['step']}{'#' + t['item'] if t['item'] != '0' else ''}: {t['out']} ({t['s']} s) {' '.join(str(t['note']).split())[:170]}")
    return "\n".join(rows)


def try_tools(app, ask, out: Path, only=(), stop=lambda: False, use=None) -> list[dict]:
    rows, path = [], os.environ["PATH"]
    for name, (tool, inputs, more, (want, says, file)) in TOOLS.items():
        if only and name not in only or not only and name in SLOW:
            continue
        if stop():
            break
        w, t0, got = world(app), time.time(), {}
        if name == "old_card":
            w.kept["wordcrab"] = dict(WRONG)
        os.environ["PATH"] = f"{w.bin}{os.pathsep}{path}"
        job = engine.Job({"wish": more.get("why", "")}, ask=ask, box=lang_app.box(app.base, w.desk, kept=w.kept, stopped=stop), path=out / f"{name}.json", root=w.root, stopped=stop, use=use, user=lambda q, c: "no")
        try:
            got = engine.run(job, "use_tool", {"tool": tool, "inputs": dict(inputs), **more})
            text = str(got)
            wrong = "" if re.fullmatch(want, got["is"]) else f"it ended with {got['is']}, not {want}"
            wrong = wrong or ("" if re.search(says, text, re.S | re.I) else f"\"{says}\" is not in it")
            if file and not wrong:
                there = (w.root / file[0]).read_text(encoding="utf-8") if (w.root / file[0]).is_file() else "(no file)"
                wrong = "" if re.search(file[1], there, re.M) else f"{file[0]} holds: {there[:80]}"
        except Stopped:
            wrong = "stopped"
        except Exception as exc:
            wrong = f"BROKE: {type(exc).__name__}: {exc}"
        finally:
            os.environ["PATH"] = path
        rows.append({"name": name, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": sum(len(t.get("asked") or ()) for t in job.d["root"].get("trace", [])), "got": {k: str(v)[:500] for k, v in got.items()}, "trail": told(job.d)})
        report(out, "Use a tool, real model", rows)
        for big in w.root.glob("*.bin"):
            big.unlink(missing_ok=True)
    tidy_up()
    return rows


def try_find(app, ask, out: Path, only=(), stop=lambda: False, use=None) -> list[dict]:
    from tasks import loops_try
    asks = {n: (wish, PLACE[tuple(places)], folder, must, file) for n, (wish, places, _g, _d, folder, file, must, _s) in loops_try.ASKS.items()}
    asks |= {n: (q, about, folder, must, "") for n, (q, about, folder, must) in MORE.items()}
    rows, path = [], os.environ["PATH"]
    for name, (question, about, folder, must, file) in asks.items():
        if only and name not in only:
            continue
        if stop():
            break
        w, t0, got = world(app, programs=()), time.time(), {}
        root = w.root if folder in ("", "world") else Path(folder)
        if folder not in ("", "world"):               # looking is allowed there, changing is not: only the world is open
            w.access.roots.append(root) if root.is_dir() and not file else None
        job = engine.Job({"wish": question}, ask=ask, box=lang_app.box(app.base, w.desk, kept=w.kept, stopped=stop), path=out / f"{name}.json", root=root, stopped=stop, use=use, user=lambda q, c: "no", base=app.base, opt=w.access.opt, minutes=30)
        try:
            got = engine.run(job, "find_out", {"question": question, "about": about, **({"file": str(w.root / file)} if file else {})})
            text = got.get("text", "") + (Path(got["saved"]).read_text(encoding="utf-8") if got.get("saved") else "")
            wrong = "" if re.search(must, text, re.S | re.I) else f"\"{must}\" is not in it"
        except Stopped:
            wrong = "stopped"
        except Exception as exc:
            wrong = f"BROKE: {type(exc).__name__}: {exc}"
        rows.append({"name": name, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": 0, "got": f"{got.get('is')}: \"{question}\"\n{text if got else ''}", "trail": told(job.d)})
        report(out, "Find out, real model: READ the answers", rows)
    os.environ["PATH"] = path
    return rows


def report(out: Path, title: str, rows: list[dict]) -> None:
    (out / "summary.md").write_text(f"# {title}: {sum(r['ok'] for r in rows)}/{len(rows)}\n\n" + "\n".join(
        f"## {'OK ' if r['ok'] else 'BAD'} {r['name']} ({r['seconds']} s, {r['asked']} questions){': ' + r['wrong'] if r['wrong'] else ''}\n{r['trail']}\n=> {r['got']}\n" for r in rows), encoding="utf-8")


def run(app, out: Path, part: str = "tools", only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    ask = lang_app.asker(app.server.status()["port"], stop)
    from tasks import lang_fresh, lang_fresh2, lang_fresh3, lang_gate
    if part in ("fresh", "fresh2", "fresh3", "gate"):
        lang_gate.play(app, ask, out, only, stop, use, {"fresh": lang_fresh.JOBS, "fresh2": lang_fresh2.JOBS, "fresh3": lang_fresh3.JOBS}.get(part), "The gate, real model" if part == "gate" else f"Jobs it was never tuned on ({part})", times)
        return
    if part in ("sort", "plan", "code", "code_both", "saved", "checks", "steps", "steps_both", "bare", "trail"):           # his design, each part with its own jobs
        import importlib
        own = importlib.import_module(f"tasks.lang_{part.partition('_')[0]}")
        own.run(app, ask, out, only, stop, use, times, *(["both"] if part in ("code_both", "steps_both") else [True] if part == "code" else []))
        return
    if part == "plan_look":
        from tasks import plan_look
        plan_look.run(app, ask, out, only, stop, use, times)
        return
    if part == "job":
        from tasks import job_try
        job_try.run(app, ask, out, only, stop, use, times)
        return
    if part == "stack":
        from tasks import stack_try
        stack_try.run(app, ask, out, only, stop, use, times)
        return
    if part == "why":
        from tasks import why_look
        why_look.run(app, ask, out, only, stop, use, times)
        return
    if part == "long":
        from tasks import trail_try
        trail_try.run(app, ask, out, only, stop, use, times)
        return
    if part in ("old", "new"):
        from tasks import lang_old
        lang_old.play(app, out, only, stop, part)
        return
    if part == "saved":
        from tasks import lang_saved
        lang_saved.play(app, ask, out, only, stop, use, times)
        return
    from tasks import lang_chat
    {"tools": try_tools, "find": try_find, "chat": lang_chat.play}[part](app, ask, out, only, stop, use)
