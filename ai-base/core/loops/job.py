"""FIND OUT > OUTPUT as one job: the model (or the user) only says where to look, how deep, and what should come out."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import engine, files, find, output, web

PLACES = {"the web": "web", "files and folders": "files", "code": "files", "a log or a program's output": "files"}


def sources(look_in) -> list[str]:
    """What of it these loops can do; [] = not theirs (the state of the PC, a device)."""
    out = [PLACES.get(p, "") for p in look_in or []]
    return [] if "" in out else sorted(set(out))          # files before the web: what is here is quicker, and often enough


def save_to(path: Path):
    def save(d: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    return save


def run(wish: str, places: list[str], *, ask, path: Path, give: str = "answer", depth: str = "quick", rules=(), file: str = "", root=None, base=None, opt=None, allowed=lambda tool, args: True,
        write=None, stopped=lambda: False, say=lambda text: None, make=None) -> dict:
    """Both functions, one after the other. Everything is kept in one file per run, step by step: the page shows it, and a stopped run goes on there.
    make(place): the source, for tests."""
    store = {"wish": wish, "places": places, "give": give, "depth": depth, "file": file, "at": time.strftime("%Y-%m-%d %H:%M"), "find": {}, "output": {}, "state": "running"}
    try:
        store.update(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    keep = save_to(path)
    make = make or (lambda p: web.Web(base, opt, allowed) if p == "web" else files.Files(root))
    facts, still, pages, questions, status = [], [], {}, [], []
    try:
        for place in places:
            d = store["find"].setdefault(place, {"wish": wish, "depth": depth, "rules": list(rules)})
            if d.get("status") is None:
                src = make(place)
                engine.run(find.loop(src), find.Find(d, src, ask=ask, stopped=stopped, say=say), lambda _d: keep(store))
            shift = len(facts)
            facts += [{**f, "id": f["id"] + shift, "question": f"{place}{f['question']}"} for f in d["facts"]]
            questions += [{**q, "id": f"{place}{q['id']}"} for q in d["questions"]]
            pages.update(d["pages"])
            status.append(d["status"])
            still.append([f"{o}" + (f" (looked {'on the web' if place == 'web' else 'in the files'})" if len(places) > 1 else "") for o in d["open"]])
        open_ = [o for one in still for o in one] if "complete" not in status else []      # one place answered it all: what the other did not have does not matter
        d = store["output"] or store["output"].update(wish=wish, kind=give, rules=list(rules), file=file, facts=facts, open=open_, pages=pages, questions=questions) or store["output"]
        if not d.get("chat"):
            engine.run(output.LOOP, output.Out(d, write=write, spare=path.parent / "kept", ask=ask, stopped=stopped, say=say), lambda _d: keep(store))
        store["state"] = "nothing" if not facts else "partly" if open_ else "complete"
    except engine.Stopped:
        store["state"] = "stopped"
        keep(store)
        raise
    keep(store)
    return store


def tables() -> list[dict]:
    """Every loop as data, for the page."""
    return [engine.table(find.loop(web.Web)), engine.table(find.loop(files.Files)), engine.table(output.LOOP)]
