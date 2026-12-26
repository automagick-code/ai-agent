"""Passwords from a CSV file that he exported himself from his browser (Chrome, Edge, Brave or Firefox). The app never opens a browser's own password files.

Everything comes in without a tick. The file itself can be read by anybody: the page says so and offers to delete it."""
from __future__ import annotations

import csv
import io
import os
import secrets
import time
from pathlib import Path

from . import pass_store, site_rules

_last: dict[str, str] = {}                            # app folder -> the file that was taken in last, the only one the page may delete


def _rows(text: str) -> list[dict]:
    rows = csv.DictReader(io.StringIO(text, newline=""))
    try:
        heads = {str(h or "").strip().lower(): h for h in rows.fieldnames or []}
        if not {"url", "username", "password"} <= set(heads):
            raise ValueError("This is no password file of Chrome, Edge, Brave or Firefox: it needs the columns url, username and password. Nothing was taken in.")
        return [{k: str(r.get(h) or "") for k, h in heads.items() if k in ("name", "url", "username", "password")} for r in rows]
    except csv.Error:
        raise ValueError("The file is damaged. Nothing was taken in.") from None


def add_many(base, new: list[dict], by: str) -> tuple[int, int]:
    """From a file: all of them without a tick, saved in one go. (kept, already here)."""
    with pass_store._lock:
        rows, known = pass_store._load(base), 0
        names, there = {r["name"].lower() for r in rows}, {(r["host"], r["user"]) for r in rows}
        for one in new:
            if (one["host"], one["user"]) in there:
                known += 1
                continue
            first = " ".join(one["name"].split())[:60] or one["host"]
            name = next(n for n in (first, f"{first} ({one['user']})", *(f"{first} {i}" for i in range(2, 100_000))) if n.lower() not in names)
            names.add(name.lower())
            there.add((one["host"], one["user"]))
            rows.append({"id": secrets.token_hex(6), "name": name, "host": one["host"], "user": one["user"][:200], "sealed": pass_store._seal(one["password"]), "tick": False, "by": by, "time": time.time()})
        pass_store._save(base, rows)
    return len(new) - known, known


def take(base, path: str) -> str:
    """Reads the file, keeps what is new. The answer holds only counts."""
    file = Path(path)
    if file.suffix.lower() != ".csv" or not file.is_file() or file.stat().st_size > 20_000_000:
        raise ValueError("Pick the .csv file you exported from your browser.")
    try:
        text = file.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("The file is not in the usual writing (UTF-8). Nothing was taken in.") from None
    new, left = [], 0
    for r in _rows(text):
        try:
            host = site_rules.host(r["url"])
            pass_store.check(r["password"])
        except ValueError:                            # apps, addresses at home, empty ones
            left += 1
            continue
        new.append({"name": r.get("name") or site_rules.entry(host), "host": host, "user": r["username"], "password": r["password"]})
    kept, known = add_many(base, new, by="your file")
    _last[str(base)] = str(file)
    return (f"{kept} taken in" + (f", {known} were here already" if known else "") + (f", {left} left out (no website, or empty)" if left else "") + ". None has a tick yet. "
            f"CAREFUL: {file.name} holds all these passwords in plain text; anybody who opens it can read them.")


def file(base) -> str:
    """The file that still lies there, by name."""
    path = _last.get(str(base), "")
    return Path(path).name if path and Path(path).is_file() else ""


def delete(base) -> str:
    path = _last.pop(str(base), "")
    if not path or not Path(path).is_file():
        raise ValueError("There is no such file any more.")
    os.unlink(path)
    return f"{Path(path).name} is deleted for good."
