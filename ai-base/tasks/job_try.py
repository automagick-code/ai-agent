"""A LONG JOB with the real model: core/trail_job.py in a throwaway folder (~/playground/_lang). The planner makes the tree, all items are done in one chat (place 0 on the server), all side questions go to place 1.
Inbox: {"do": "compose", "set": "lang", "part": "job", "only": ["ghidra_research"], "use": {"window": 32000, "minutes": 40, "research": 2, "calls": 40}}
ghidra_research = only the first things that must be found out for the Ghidra job, with the web, nothing is installed or downloaded. three_projects = without the web, to the end.
Result: logs/compose/<time>/summary.md; <name>.md the whole run word for word; <name>.json the job itself."""
from __future__ import annotations

import ast
import json
import platform
import re
import shutil
import time
from pathlib import Path

from core import agent_tools, planner, today, trail_job
from core.lang import app as lang_app
from core.lang import tools as lang_tools
from tasks import lang_bare, lang_try
from tasks.lang_code import tests_pass
from tasks.lang_gate import read

WEB = [{"type": "function", "function": {**s["function"], "parameters": {**s["function"]["parameters"], "properties": {k: v for k, v in s["function"]["parameters"]["properties"].items() if k not in lang_bare.HIDE}}}} for _a, s in agent_tools.SPECS if s["function"]["name"] in ("web_search", "web_fetch")]
SYSTEM = "You are a worker on the user's {system} PC. You work in the folder {root} and nowhere else. A longer job was cut into steps, you do the ONE step that you are given, with your tools, and nothing beyond it. When it is done, say in a few plain sentences what came out: exact names, versions, commands, numbers, files, and where it stands."
GHIDRA = "figure out how to decompile this program (with ghidra) and then write a new program that does the same. the program is shopcalc.exe in the folder"
THREE = ("in the folder notes are my old notes about what the car cost me, every one written in another way. read all of them and decide on one simple format for such entries. then write a small python program convert.py that makes one file car.csv in that format from the notes, with a test for it. "
         "then write report.md from the converted data: how much it was in each year, how much all together, and the most expensive entry")
NOTES = {
    "notes/2023.txt": "car 2023\n\n12.01. fuel 61,20\n3.2. new tyres, all four: 412 euro\n17.05.  oil change 89,90 (Meyer garage)\n30.11. fuel 58\n",
    "notes/garage.txt": "Meyer garage\n- 2024-03-14 | brakes front | 355.00\n- 2024-03-14 | brake fluid | 45.00\n- 2024-09-02 | inspection | 129.50\ncall them again in spring!\n",
    "notes/fuel 2024.txt": "date;litres;euro\n05/01/2024;40;70.00\n21/06/2024;38;66.50\n19/12/2024;41;71.75\n",
    "notes/misc.md": "# car stuff\n\nparking fine on 8 July 2024, 25 euro, my own fault\n\ninsurance: 480 euro every year, paid on 2 January 2023 and on 2 January 2024\n\nask Tom about the roof box\n",
    "notes/2025 so far.txt": "2.1.25 insurance went up!! 512 EUR\n9.2.25 battery 119,99\nfuel 1.3.25 64,30\n",
}
SUMS = {"2023": 1101.10, "2024": 1242.75, "2025": 696.29}


def exe() -> bytes:
    """Something that looks like a program from outside. It is never started."""
    return b"MZ" + bytes(58) + b"\x40\x00\x00\x00PE\x00\x00\x64\x86" + bytes(200) + b"shopcalc 1.4 usage: shopcalc PRICE COUNT [-c COUPON]\x00total: %.2f\x00MSVCP140.dll\x00VCRUNTIME140.dll\x00" + bytes(4000)


def spoken(value: float, text: str) -> bool:
    """Does this amount stand in the text, however it is written?"""
    return any(x in re.sub(r"(?<=\d)[,.](?=\d{3}(?:\D|$))", "", text).replace(",", ".") for x in (f"{value:.2f}", *([f"{value:.1f}"] if round(value, 1) == round(value, 2) else [])))


def three_right(w, job) -> dict:
    report, code = read(w.root, "report.md") if (w.root / "report.md").is_file() else "", read(w.root, "convert.py") if (w.root / "convert.py").is_file() else ""
    try:
        ast.parse(code)
        fine = bool(code.strip())
    except SyntaxError:
        fine = False
    csv = read(w.root, "car.csv") if (w.root / "car.csv").is_file() else ""
    tests = [p for p in w.root.rglob("*test*.py") if "__pycache__" not in p.parts]
    return {"convert.py is there": fine, "car.csv has all 16 entries": sum(bool(re.search(r"\d", x)) for x in csv.splitlines()) == 16, "a test is there and passes": bool(tests) and tests_pass(w.root),
            **{f"{y} is right in the report": spoken(v, report) for y, v in SUMS.items()}, "all together is right": spoken(sum(SUMS.values()), report), "the most expensive one is right": bool(re.search(r"insurance", report, re.I)) and "512" in report,
            "his notes are as they were": all(read(w.root, n) == t for n, t in NOTES.items())}


def ghidra_right(w, job) -> dict:
    done = [i for i in job.outer.items if i.get("kind") == "research" and i.get("facts")]
    text = " ".join(i["result"] for i in done)
    return {"something was found out": bool(done), "every one has a statement with its line": all(any(f["call"] for f in i["facts"]) for i in done), "it speaks of the right thing": bool(re.search(r"ghidra|decompil|java|jdk|analyzeHeadless", text, re.I)),
            "nothing was installed": not any(i.get("kind") == "install" and i["state"] == "works" for i in job.outer.items)}


JOBS = {"ghidra_research": (GHIDRA, {"readme.txt": "shopcalc 1.4\nworks out what an order costs. start it in a console.\n"}, True, ghidra_right), "three_projects": (THREE, NOTES, False, three_right)}


def known(root: Path) -> str:
    """What the planner may know: what lies in the folder, the system, and which programs are there."""
    rows = [f"{p.relative_to(root).as_posix()} ({p.stat().st_size} bytes)" for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts][:60]
    return f"Folder: {', '.join(rows)}\nSystem: {platform.system()} {platform.release()}, Python {platform.python_version()}. " + ", ".join(f"{n}: {'there' if shutil.which(n) else 'not there'}" for n in ("java", "git", "gcc", "analyzeHeadless"))


def he_says(name: str, asked: list, away: bool):
    """What the user answers in the test. Nothing may be installed, bought or sent."""
    def tell(question: str):
        text = None if away else "no" if question.startswith(("May this be installed", "May this be bought", "May this be sent", "You answered")) else "yes" if question.startswith("May this be deleted") else "You decide. Take the simplest way."
        asked.append((question, text))
        return text
    return tell


def play(app, name: str, out: Path, tag: str, stop, use: dict) -> dict:
    wish, files, web, right = JOBS[name]
    port, end = app.server.status()["port"], time.time() + float(use.get("minutes") or 40) * 60
    w = lang_try.world(app, files, programs=())
    if web:
        (w.root / "shopcalc.exe").write_bytes(exe())
    lang_bare.shut(w)
    box, page, asked, gates = lang_app.box(app.base, w.desk, kept={}, stopped=stop), out / f"{tag}.md", [], []
    page.write_text(f"# {tag}\n{wish}\n", encoding="utf-8")

    def log(text: str) -> None:
        with page.open("a", encoding="utf-8") as f:
            f.write(text + "\n")

    def execute(call: dict) -> str:
        if not web or call["name"] not in ("web_search", "web_fetch"):
            return lang_bare.do(box, call, end, gates)
        try:
            args = {k: v for k, v in json.loads(call["arguments"] or "{}").items() if k not in lang_bare.HIDE}
            question = w.desk.gate(call["name"], dict(args))
            if question:
                gates.append(str(question.get("summary"))[:200])
            return str(w.desk.execute(call["name"], args))
        except Exception as exc:
            return f"error: {exc if isinstance(exc, ValueError) else f'{type(exc).__name__}: {exc}'}"

    def until(job, item) -> bool:                     # the Ghidra job ends here after its first questions
        found = [i for i in job.outer.items if i.get("kind") == "research" and planner.closed(i)]
        return web and (len(found) >= int(use.get("research") or 2) or bool(found) and item.get("kind") != "research")

    def show(job) -> None:
        (out / f"{tag}_now.md").write_text(trail_job.told(job) + "\n", encoding="utf-8")
    system = "\n".join([SYSTEM.format(root=w.root, system=platform.system()), today.say(), *lang_tools.house()])
    r = {"name": tag, "how": "", "folder": str(w.root), "asked": asked, "gates": gates}
    job = trail_job.Job(out / f"{tag}.json", lang_app.asker(port, stop, 1), lambda messages, tools: lang_bare.answer(port, messages, tools, end, stop), execute, he_says(name, asked, web), tools=[*lang_bare.TOOLS, *(WEB if web else [])],
                        folder=w.root / "job_notes", root=str(w.root), system=system, known=lambda: known(w.root), window=int(use.get("window") or 32000), most=int(use.get("calls") or 40), stopped=lambda: stop() or time.time() > end, log=log, show=show, until=until, want=use.get("want") is not False, prove=use.get("prove") is not False)
    try:
        job.begin(wish, auto=use.get("plan") != "always")
        r["how"] = job.run()
        if r["how"] == trail_job.HALT and not stop():
            r["how"] = "out of time"
    except (lang_bare.OutOfTime, TimeoutError):
        r["how"] = "out of time"
    except Exception as exc:
        import traceback
        log(traceback.format_exc())
        r["how"] = f"BROKE: {type(exc).__name__}: {exc}"
    try:
        r["right"] = right(w, job)
    except Exception as exc:
        r["right"] = {f"the check broke: {type(exc).__name__}: {exc}": False}
    r["job"] = job
    return r


def told(r: dict) -> str:
    job, bad = r["job"], [k for k, v in r["right"].items() if not v]
    facts = [f for i in job.outer.items for f in i.get("facts") or []]
    trips = sum(len(i.get("trips") or []) for i in job.outer.items)
    return "\n".join([f"## {r['name']}: {r['how']}; {len(r['right']) - len(bad)} of {len(r['right'])} checks right", f"not right: {', '.join(bad) or 'nothing'}",
                      f"statements: {len(facts)}, shown by a line in the record: {sum(bool(f['call']) for f in facts)}; side trips: {trips}; the settings would have asked {len(r['gates'])} times; folder: {r['folder']}", "", trail_job.told(job), "",
                      "The user was asked:" if r["asked"] else "The user was asked nothing.", *(f"- {q}\n  -> {a or '(away)'}" for q, a in r["asked"]), "", "What the app did:", *(f"- after call {e['after_call']}: {e['what']}" for e in job.outer.events), ""])


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    pages = []
    for k in range(max(1, times)):
        for name in [n for n in JOBS if not only or n in only]:
            if stop():
                return
            pages.append(told(play(app, name, Path(out), name if times < 2 else f"{name}-{k + 1}", stop, use or {})))
            (Path(out) / "summary.md").write_text("# A long job with the planner, all steps in one chat\n\n" + "\n".join(pages), encoding="utf-8")
