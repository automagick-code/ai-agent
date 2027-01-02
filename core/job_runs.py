"""EACH RUN OF A TIMED JOB, STEP BY STEP (his word 12-31 21:03: "collapse the whole run and then just show the result", and he could not see whether it makes its spreadsheet). A run still begins with an empty context in a hidden chat of its own; what happened in it is kept here, for the chat of the job (static/js/job_run.js): the events in the order they came, and the files the run left.
One file for each run in job_runs/, gone after 30 days. Beside it: what of a table can be shown in the page (sheet_look.py)."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from . import home

DAYS, MOST, TEXT = 30, 1500, 6000                     # days kept; events of one run; letters of one step
SKIP = {"node_modules", "__pycache__", "venv", "env", "_helpers", "_backup_original"}
CODE = {".py", ".pyc", ".log", ".tmp", ".bak", ".lock", ".new", ".db", ".db-journal", ".db-wal", ".db-shm"}      # what a job needs for itself
FIRST = (".xlsx", ".csv", ".tsv", ".ods", ".docx", ".pdf", ".md", ".html", ".txt")
_lock = threading.Lock()
_live: dict[str, dict] = {}                           # chat of the run -> {"events", "grows"}
_last: dict[str, dict] = {}                           # what just ended, until ring() has made its result


def _file(base, run: str) -> Path:
    if not re.fullmatch(r"[\w-]{1,80}", str(run)):
        raise ValueError("There is no such run.")
    return home.kept(base) / "job_runs" / f"{run}.json"


def begin(run: str) -> None:
    with _lock:
        _live[run] = {"events": [], "grows": None, "began": time.time(), "changed": []}


def event(run: str, ev: dict) -> None:
    """Words that grow are put together for a second, so that it stays a short list."""
    kind = ev.get("type")
    if kind not in ("content", "reasoning", "tool", "checked", "cut", "error", "changed", "got", "said"):
        return
    with _lock:
        r = _live.get(run)
        if r is None:
            return
        g = r["grows"]
        if g and (kind != g["type"] or time.time() - g["at"] > 1.5):
            r["events"].append({"type": g["type"], "text": g["text"]})
            g = r["grows"] = None
        if kind in ("content", "reasoning"):
            if g:
                g["text"] += str(ev.get("text") or "")
            else:
                r["grows"] = {"type": kind, "text": str(ev.get("text") or ""), "at": time.time()}
            return
        if kind == "changed":
            r["changed"] += [str(f) for f in ev.get("files") or []]
            return
        keep = {k: v for k, v in ev.items() if k in ("type", "name", "detail", "ok", "result", "say", "message", "state", "before", "after", "seconds", "took", "notes", "files", "text")}
        for k in ("result", "notes", "detail"):
            if isinstance(keep.get(k), str) and len(keep[k]) > TEXT:
                keep[k] = keep[k][:TEXT] + "\n(shortened here)"
        r["events"].append({**keep, "at": time.time()})


def end(base, run: str, folders=()) -> None:
    with _lock:
        r = _live.pop(run, None)
    if r is None:
        return
    if r["grows"]:
        r["events"].append({"type": r["grows"]["type"], "text": r["grows"]["text"]})
    _last[run] = {"run": run, "began": r["began"], "files": files(folders, r["began"], r["changed"]), "spent": spent(r["events"], time.time() - r["began"])}
    together: list = []
    for e in r["events"]:
        if together and e["type"] in ("content", "reasoning") and together[-1]["type"] == e["type"]:
            together[-1]["text"] += e["text"]
        else:
            together.append(dict(e))
    try:
        file = _file(base, run)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(together[-MOST:], ensure_ascii=False), encoding="utf-8")
        for old in file.parent.glob("*.json"):
            if old.stat().st_mtime < time.time() - DAYS * 86400:
                old.unlink()
    except OSError:
        pass                                          # the result counts, not how it came about


def spent(events: list[dict], whole: float) -> dict:
    """Where the time of a run went: {whole, model, other, sites: [[website, seconds, times], ...]}. The model = all that was no tool: reading, thinking, writing."""
    sites, other = {}, 0.0
    for e in events:
        took = float(e.get("took") or 0) if e.get("type") == "tool" else 0
        m = re.search(r"https?://(?:www\.)?([\w.-]+)", str(e.get("detail") or "")) if took and e.get("name") in ("web_fetch", "browser") else None
        name = m[1].lower() if m else "searching" if e.get("name") == "web_search" else ""
        if not name and e.get("name") == "browser" and sites:      # a press or a look on the page that is open
            name = next((s for s in reversed(sites) if s != "searching"), "")
        if name:
            one = sites.pop(name, [0.0, 0])
            sites[name] = [one[0] + took, one[1] + 1]
        else:
            other += took
    rows = sorted(([n, round(s), k] for n, (s, k) in sites.items()), key=lambda x: -x[1])
    return {"whole": round(whole), "model": max(0, round(whole - other - sum(s for s, _k in sites.values()))), "other": round(other), "sites": rows[:20]}


def ended(run: str) -> dict:
    """{run, began, files} of a run that has just ended, once."""
    return _last.pop(run, {})


def asks(run: str, ev: dict | None) -> None:
    """A question that waits for him in this run; None: it is over."""
    with _lock:
        if run in _live:
            _live[run]["ask"] = ev


def sees(run: str) -> None:
    """He has this run in front of him, and has touched mouse or keys a moment ago (static/js/job_live.js)."""
    with _lock:
        if run in _live:
            _live[run]["seen"] = time.time()


def there(run: str) -> bool:
    """Is he there, so that a question can be asked? (his word 01-01 15:22: it should be like a normal chat)"""
    with _lock:
        return time.time() - (_live.get(run) or {}).get("seen", 0) < 15


def look(base, run: str, after: int = 0) -> dict:
    """{events from after on, n, over, ask}: also while it runs, then with the words that are being written."""
    with _lock:
        r = _live.get(run)
        if r is not None:
            if r["grows"]:
                r["events"].append({"type": r["grows"]["type"], "text": r["grows"]["text"]})
                r["grows"] = None
            return {"events": r["events"][after:], "n": len(r["events"]), "over": False, "ask": r.get("ask")}
    try:
        rows = json.loads(_file(base, run).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"events": [], "n": 0, "over": True, "gone": True}
    return {"events": rows[after:], "n": len(rows), "over": True}


def in_words(base, run: str, most: int = 12000) -> str:
    """What happened in a run, for the model of the chat (search_chats with run)."""
    got, out = look(base, run), []
    if got.get("gone"):
        return "The steps of that run are not there any more (they are kept for 30 days)."
    for e in got["events"]:
        if e["type"] == "tool":
            out.append(f"STEP {e.get('name')} {e.get('detail') or ''} -> {'ok' if e.get('ok') else 'FAILED'}: {' '.join(str(e.get('result') or '').split())[:400]}")
        elif e["type"] in ("content", "reasoning", "said"):
            out.append({"content": "WROTE: ", "reasoning": "THOUGHT: ", "said": "THE USER SAID: "}[e["type"]] + " ".join(str(e.get("text") or "").split())[:600])
    text = "\n".join(out)
    return text if len(text) <= most else text[:most // 3] + "\n(a part in the middle is left out)\n" + text[-most * 2 // 3:]


def files(folders, since: float, also=()) -> list[dict]:
    """[{path, size, new}]: what he could want to open, made or changed since then, tables first. also: files the run is known to have changed, wherever they lie."""
    found, seen = {}, 0
    for folder in {str(f) for f in folders if f}:
        for at, dirs, names in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP]
            seen += len(names)
            for n in names:
                _put(found, os.path.join(at, n), since)
            if seen > 20000:
                break
    for p in also:
        _put(found, p, since)
    rank = lambda f: (next((i for i, x in enumerate(FIRST) if f["path"].lower().endswith(x)), 99), -f["at"])      # noqa: E731
    return [{k: f[k] for k in ("path", "size", "new")} for f in sorted(found.values(), key=rank)[:12]]


def _put(found: dict, path: str, since: float) -> None:
    name = os.path.basename(path)
    if name.startswith((".", "~$")) or os.path.splitext(name)[1].lower() in CODE:
        return
    try:
        s = os.stat(path)
    except OSError:
        return
    if s.st_mtime >= since - 1:
        born = getattr(s, "st_birthtime", s.st_ctime if os.name == "nt" else 0)
        found[os.path.normcase(os.path.abspath(path))] = {"path": path, "size": s.st_size, "new": born >= since - 1, "at": s.st_mtime}
