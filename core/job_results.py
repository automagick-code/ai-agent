"""THE PAGE "RESULTS" (his word 12-29 20:34: "so that I don't have to go searching through all my chats"): what every timed job found, one row for each run, newest first. Kept beside his chats in job_results.json.
The model ends a run with RESULT, SHORT and ITEM lines (job_form.order); the app reads them, takes them out of the text, and sends his phone that and nothing else. No such lines: the first words of the answer, and nobody claims that something was found."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from . import home

MOST, LONG = 500, 20_000
_lock = threading.RLock()
FOUND = re.compile(r"(?im)^\W*RESULT\W*:\W*(found|nothing)\b.*$")
SHORT = re.compile(r"(?im)^\W*SHORT\W*:\s*(.+)$")
ITEM = re.compile(r"(?im)^\W*ITEM\W*:\s*(.+)$")


def _file(base) -> Path:
    return home.kept(base) / "job_results.json"


def _load(base) -> list[dict]:
    try:
        rows = json.loads(_file(base).read_text(encoding="utf-8"))
        return rows if isinstance(rows, list) else []
    except (OSError, ValueError):
        return []


def _save(base, rows: list[dict]) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(rows[-MOST:], ensure_ascii=False), encoding="utf-8")
    os.replace(temp, file)


def read(text: str) -> dict:
    """{found: True, False or None (it did not say), short, items: [{what, price, link, why}], text: the rest}"""
    text = str(text or "").strip()
    said, items = FOUND.findall(text), []
    for line in ITEM.findall(text):
        parts = [p.strip(" *`") for p in line.split("|")]
        link = next((m[0].rstrip(").,>") for p in parts if (m := re.search(r"https?://[^\s\"'<>\])]+", p))), "")
        rest = [p for p in parts if not re.search(r"https?://", p)] + ["", "", ""]
        items.append({"what": rest[0][:200], "price": rest[1][:60], "link": link[:900], "why": rest[2][:300]})
    short = next(iter(SHORT.findall(text)), "").strip(" *")
    rest = ITEM.sub("", SHORT.sub("", FOUND.sub("", text))).strip()
    found = None if not said else said[-1].lower() == "found"
    if not short:
        short = next((ln.strip("#*- ") for ln in rest.splitlines() if ln.strip("#*- ")), "")
    return {"found": found, "short": short[:400], "items": items[:40], "text": rest[:LONG]}


def words(r: dict, name: str = "") -> str:
    """The same for the chat and for his phone: short, understood alone."""
    lines = [f"**{name}**" if name else "", r["short"] or "It ended without a result."]
    lines += [f"- {' \u00b7 '.join(filter(None, (i['what'], i['price'], i['why'])))}" + (f"\n  {i['link']}" if i["link"] else "") for i in r["items"][:15]]
    if len(r["items"]) > 15:
        lines.append(f"And {len(r['items']) - 15} more, on the page Results.")
    return "\n".join(filter(None, lines))


def add(base, e: dict, name: str, r: dict, bad: bool = False, sent: bool = False) -> dict:
    with _lock:
        rows = _load(base)
        row = {"id": max((x["id"] for x in rows), default=0) + 1, "job": e.get("id"), "name": name, "at": time.time(), "chat": e.get("chat") or "", "folder": e.get("folder") or "", "bad": bad, "sent": sent, "seen": False, **r, **{k: e[k] for k in ("run", "began", "files", "spent") if k in e}}
        _save(base, [*rows, row])
        return row


def listing(base, job: int | None = None, found: bool = False) -> list[dict]:
    with _lock:
        return [r for r in reversed(_load(base)) if job in (None, r["job"]) and (not found or r["found"])]


def last(base) -> dict[int, dict]:
    """The newest row of each job."""
    out: dict = {}
    for r in _load(base):
        out[r["job"]] = r
    return out


def _new(r: dict) -> bool:
    """Worth his look, and not ticked off. A run that found nothing and made no file is not."""
    return not r["seen"] and bool(r["found"] is not False or r["bad"] or r.get("files"))


def fresh(base) -> int:
    return sum(map(_new, _load(base)))


def waiting(base) -> dict[str, list[int]]:
    """job -> its results that he has not ticked off."""
    out: dict = {}
    for r in _load(base):
        if _new(r):
            out.setdefault(str(r["job"]), []).append(r["id"])
    return out


def seen(base, ids=None) -> None:
    """ids: only these; None = all."""
    with _lock:
        rows = _load(base)
        _save(base, [{**r, "seen": True} if ids is None or r["id"] in ids else r for r in rows])


def forget(base, ids) -> None:
    with _lock:
        _save(base, [r for r in _load(base) if r["id"] not in set(ids)])
