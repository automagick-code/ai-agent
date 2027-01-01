"""What was answered in the short tests: one line for each answer in %LOCALAPPDATA%\\Symphony\\short_results.jsonl, beside role_results.jsonl; both copies of the app read and write it. And his own word about single cases (short_cases.json)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .. import shared_model
from ..store import JsonStore
from . import bank

LONG = 5000
_read: dict = {"stamp": None, "rows": []}


def file() -> Path:
    return shared_model.folder() / "short_results.jsonl"


def cases_file() -> JsonStore:
    """{"back": [cases he wants in, whatever the numbers say], "off": [cases he does not want], "kinds_off": [whole kinds of work he does not want tested]}"""
    return JsonStore(shared_model.folder() / "short_cases.json", {"back": [], "off": [], "kinds_off": []})


def stamp() -> tuple:
    out = []
    for p in (file(), shared_model.folder() / "short_cases.json", shared_model.folder() / "short_own.json"):
        try:
            st = p.stat()
            out.append((str(p), st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((str(p), 0, 0))
    return tuple(out)


def _lines() -> list[dict]:
    out = []
    try:
        for line in file().read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("reset"):                      # another file stands behind this name now (web/model_renew.py)
                out = [r for r in out if r["model"] != row["model"]]
            elif row.get("case"):
                out.append(row)
    except OSError:
        pass
    return out


def rows() -> list[dict]:
    """The answers that count: to questions as they are asked today, each one once (the newest)."""
    now = stamp()
    if _read["stamp"] != now:
        known, out = bank.all_(), {}
        for r in _lines():
            if r["case"] in known and r["mark"] == bank.mark(r["case"], r["seed"]):
                out[(r["model"], r["case"], r["seed"], r.get("try", 1))] = r
        _read.update(stamp=now, rows=list(out.values()))
    return _read["rows"]


def _add(rows_: list[dict]) -> None:
    file().parent.mkdir(parents=True, exist_ok=True)
    with file().open("a", encoding="utf-8") as f:
        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows_))


def keep(model: dict, case: str, seed: int, again: int, said: dict, points: float, why: str) -> dict:
    """model: {"key", "label", "build"}."""
    row = {"at": time.time(), "model": model["key"], "label": model.get("label") or model["key"], "quant": model["key"].split("::")[-1], "build": model.get("build") or "", "case": case, "seed": seed, "try": again, "mark": bank.mark(case, seed),
           "points": points, "why": why[:600], "answer": said["text"][:LONG], "calls": said["calls"], "seconds": said["seconds"], "tokens": said["tokens"], "cut": said["cut"]}
    _add([row])
    return row


def instead(model: str, rows_: list[dict]) -> None:
    """What this model answered does not count any more; rows_ are its answers now."""
    if rows_ or any(r["model"] == model for r in rows()):
        _add([{"model": model, "reset": True}, *({**r, "model": model} for r in rows_)])


def judge_again() -> int:
    """After a checker was mended: every kept answer is looked at once more, without asking a model. How many changed."""
    changed = []
    for r in rows():
        points, why = bank.judge(bank.make(r["case"], r["seed"]), {"text": r["answer"], "calls": r["calls"]})
        if points != r["points"]:
            changed.append({**r, "points": points, "why": why[:600]})
    if changed:
        _add(changed)
    return len(changed)
