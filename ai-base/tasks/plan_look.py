"""The planner's questions put to the REAL model, for a look: which plans does it make? No work is done, nothing is installed, no file but the report is written.
Inbox: {"do": "compose", "set": "lang", "part": "plan_look", "only": ["ghidra"], "use": {"force": true}, "times": 1}. force: plan the small ones too.
Result: logs/compose/<time>/summary.md with the trees; <name>.md every question with its answer."""
from __future__ import annotations

import json
import time
from pathlib import Path

from core import planner
from core.trail import Trail

JOBS = {                                              # name: (what the user says, what the app knows, which size is right)
    "ghidra": ("figure out how to decompile this program with ghidra, and then write a new program that does the same. the program is in the folder", "Folder: shopcalc.exe (1.2 MB), shopcalc.ini, readme.txt\nSystem: Windows 11, Python 3.12, no Java, no Ghidra, 200 GB free", ("long job",)),
    "website": ("i want a website for my little repair shop. people should see what i repair and the prices, and send me a message. i have never done this before", "Folder: prices.xlsx, logo.png, photos (12 pictures)\nSystem: Windows 11, Python 3.12", ("long job", "several small ones")),
    "one line": ("python main.py birthdays crashes, please fix it", "Folder: main.py, office (6 files), tests (4 files), data.json", ("one item",)),
    "downloads": ("sort my downloads", "Folder: 340 files: 120 pdf, 90 jpg, 60 zip, 40 exe, 30 others", ("one item", "several small ones")),
    "three parts": ("the office program needs a new thing: customers can have a birthday coupon. main.py should have a command that makes the coupons for this month, the invoice must take the coupon off, and the readme should say how it works", "Folder: main.py, office (6 files: customers, orders, coupons, invoice, stock, staff), tests (4 files), data.json, README.md", ("several small ones", "one item")),
    "question": ("which local model with up to 40 GB is the best one for writing python right now, and why?", "System: Windows 11, 24 GB graphics card, 64 GB memory", ("one item",)),
}


def one(ask, name: str, out: Path, force: bool, tag: str) -> str:
    text, known, right = JOBS[name]
    page, n = [f"# {name}\n{text}\n\n{known}\n"], 0

    def heard(question: str, shape: dict, system: str = "") -> dict:
        nonlocal n
        n, t0, got = n + 1, time.time(), None
        try:
            got = ask(question, shape, system)
            return got
        finally:
            page.append(f"## Question {n} ({time.time() - t0:.0f} s)\n{question}\n\n=> {json.dumps(got, ensure_ascii=False, indent=1)}\n")
            (out / f"{name.replace(' ', '_')}{tag}.md").write_text("\n".join(page), encoding="utf-8")
    t, t0 = Trail(heard), time.time()
    size = planner.big(heard, text, t)
    lines = [f"## {name}: {size} ({'right' if size in right else 'WRONG, should be ' + ' or '.join(right)})", f"\"{text}\"", ""]
    if size == "long job" or force:
        planner.plan(heard, t, planner.begin(t, text), known)
        lines += ["```", planner.tree(t), "```", *(f"- {e['what']}" for e in t.events)]
    else:
        lines.append("no planner: the worker starts at once")
    lines.append(f"\n{n} questions, {time.time() - t0:.0f} s\n")
    return "\n".join(lines)


def run(app, ask, out, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    out, pages = Path(out), []
    for k in range(max(1, times)):
        for name in [x for x in JOBS if not only or x in only]:
            if stop():
                return
            try:
                pages.append(one(ask, name, out, bool((use or {}).get("force")), f"_{k + 1}" if times > 1 else ""))
            except Exception as exc:                  # one that breaks must not take the others along
                if type(exc).__name__ == "Stopped":
                    return
                pages.append(f"## {name}: BROKE: {type(exc).__name__}: {exc}\n")
            (out / "summary.md").write_text("# Plans of the real model (only planned, nothing done)\n\n" + "\n".join(pages), encoding="utf-8")
