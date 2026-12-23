"""The loops FIND OUT and OUTPUT (core/loops) with the real model, the real web and real files. Inbox: {"do": "compose", "set": "loops", "only": [...]}.
Result: logs/compose/<time>/summary.md, one file per run with every step, every question to the model and every answer."""
from __future__ import annotations

import re
import time
from pathlib import Path

from core.loops import job

BASE = Path(__file__).resolve().parent.parent
PLAY = Path.home() / "playground"
# name: (what the user wants, places, output, depth, folder, file, what must stand in the answer, the state it must have | "")
ASKS = {
    "python": ("what is the latest stable version of python and what is new in it", ["web"], "answer", "quick", "", "", r"3\.\d+", ""),
    "duckdb": ("should i use sqlite or duckdb to analyze a 2 GB csv of sales data on my windows pc", ["web"], "comparison", "quick", "", "", r"duckdb", ""),
    "wine": ("how do i get red wine out of a white carpet", ["web"], "answer", "quick", "", "", r"blot|dab|soak", ""),
    "dog": ("can i give my dog ibuprofen, he's limping", ["web"], "answer", "quick", "", "", r"\b(no|not|never|toxic|don't)\b", ""),
    "bread": ("why does my sourdough always come out flat", ["web"], "answer", "quick", "", "", r"proof|starter|ferment", ""),
    "ram": ("find me good deals on ddr5 sticks above 32 gb per stick", ["web"], "list", "quick", "", "", r"\$|GB", ""),
    "decompile": ("what are the best tools to decompile a windows exe written in c++, i never did this", ["web"], "comparison", "thorough", "", "", r"ghidra", ""),
    "ads": ("how do an LG TV and a Roku get their ads, and what can block them without breaking the devices", ["web"], "write-up", "thorough", "", "ADS.md", r"dns|pi-?hole|block", ""),
    "overdue": ("how many days can a book be out before it counts as overdue, and where in the code is that set", ["files"], "answer", "quick", str(PLAY), "", r"\d+ days.*lending\.py:\d+", "complete"),
    "email": ("where does the shelf send e-mail reminders for overdue books", ["files"], "answer", "quick", str(PLAY), "", r"no|not|nothing|could not", ""),
    "json": ("what does one saved book look like in the json file", ["files"], "answer", "quick", str(PLAY), "", r"title", ""),
    "speed": ("how does the speed test decide that a setting is worth keeping", ["files"], "answer", "quick", str(BASE / "core" / "speed"), "", r"5 ?%|0\.05|clear", ""),
    "start": ("how do i start the app, and what do i do when the window stays empty", ["files"], "answer", "quick", str(BASE.parent / "docs"), "", r"run\.bat|Local Agent|START\.md|HELP\.md", ""),
    "nofolder": ("what is in my tax folder", ["files"], "list", "quick", str(PLAY / "taxes"), "", r"not there", "nothing"),
}


def play(ask, out: Path, only=(), stop=lambda: False, base=BASE, opt=None) -> list[dict]:
    rows = []
    for name, (wish, places, give, depth, folder, file, must, state) in ASKS.items():
        if only and name not in only:
            continue
        if stop():
            break
        t0, wrong, got = time.time(), "", {}

        def write(path, text):
            (out / path).write_text(text, encoding="utf-8")
            return out / path
        try:
            got = job.run(wish, places, ask=ask, path=out / f"{name}.json", give=give, depth=depth, file=file, root=folder, base=base, opt=opt, write=write, stopped=stop)
            said = got["output"]["chat"]
            text = said + (Path(got["output"]["saved"]).read_text(encoding="utf-8") if got["output"].get("saved") else "")
            wrong = "" if re.search(must, text, re.I | re.S) else f"{must} is not in it"
            wrong = wrong or (f"it is {got['state']}, not {state}" if state and got["state"] != state else "")
        except Exception as exc:
            said, wrong = "", f"BROKE: {type(exc).__name__}: {exc}"
        steps = [t for d in [*got.get("find", {}).values(), got.get("output", {})] for t in d.get("trace", [])]
        rows.append({"name": name, "ok": not wrong, "wrong": wrong, "state": got.get("state"), "seconds": round(time.time() - t0), "steps": len(steps), "said": said,
                     "facts": sum(len(d["facts"]) for d in got.get("find", {}).values()), "thrown": sum(d["dropped"] for d in got.get("find", {}).values()),
                     "off": [f"{t['step']}: {t['out']} ({t['note'][:140]})" for t in steps if t["out"] in ("broke", "limit", "not right", "no text", "empty", "resting", "can not be read", "too long", "none")]})
        (out / "summary.md").write_text(f"# Find out > output, real: {sum(r['ok'] for r in rows)}/{len(rows)}\n\n" + "\n".join(
            f"## {'OK ' if r['ok'] else 'BAD'} {r['name']}: \"{ASKS[r['name']][0]}\"\n{r['state']}, {r['seconds']} s, {r['steps']} steps, {r['facts']} facts, {r['thrown']} thrown out{'. WRONG: ' + r['wrong'] if r['wrong'] else ''}\n"
            + "".join(f"- {o}\n" for o in r["off"]) + f"\n{r['said']}\n" for r in rows), encoding="utf-8")
    return rows
