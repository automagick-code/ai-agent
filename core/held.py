"""The user's list: what the agent wanted to do but was not allowed to do alone. Kept in config/held.json.
Nothing waits for it. Allow runs it then, and the model is told with the next message."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import home

MOST = 200
_lock = threading.RLock()


def _file(base: Path) -> Path:
    return home.kept(base) / "held.json"


def _load(base: Path) -> dict:
    try:
        data = json.loads(_file(base).read_text(encoding="utf-8"))
        return data if isinstance(data.get("items"), list) else {"items": [], "log": []}
    except (OSError, ValueError, AttributeError):
        return {"items": [], "log": []}


def _save(base: Path, data: dict) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(file)


def add(base: Path, chat: str, name: str, args: dict, why: str, shown: str = "", about=()) -> int:
    """about: [(switch, the exact thing, in words)]: what "always" and "in this project" count for (core/grants.py)."""
    with _lock:
        data = _load(base)
        for x in data["items"]:                     # asked for again: still one line on the list
            if x["state"] == "open" and x["name"] == name and x["args"] == args:
                return x["id"]
        number = max((x["id"] for x in data["items"]), default=0) + 1
        data["items"].append({"id": number, "chat": chat, "name": name, "args": args, "why": why, "shown": shown,
                              "time": time.time(), "state": "open", "result": "", "about": [list(a) for a in about]})
        closed = [x for x in data["items"] if x["state"] != "open"]
        for old in closed[:max(len(data["items"]) - MOST, 0)]:
            data["items"].remove(old)
        _save(base, data)
        return number


def log(base: Path, chat: str, name: str, args: dict, why: str, reason: str) -> None:
    """What the model did after thinking twice, with its reason."""
    with _lock:
        data = _load(base)
        what = str(args.get("command") or args.get("path") or "")[:300]
        data.setdefault("log", []).append({"time": time.time(), "chat": chat, "name": name, "what": what, "why": why, "reason": reason[:400]})
        data["log"] = data["log"][-MOST:]
        _save(base, data)


def listing(base: Path) -> dict:
    from . import held_words
    data = _load(base)
    rows = [{**x, "said": held_words.said(x), "moment": x["name"] in held_words.MOMENT} for x in reversed(data["items"]) if not held_words.over(x)]
    return {"items": rows[:60], "log": list(reversed(data.get("log") or []))[:60]}


def forget(base: Path, numbers: list[int]) -> int:
    """Off the list without a word to the model: he does not care, or that moment is over."""
    with _lock:
        data, n = _load(base), 0
        for x in data["items"]:
            if x["id"] in numbers and x["state"] == "open":
                x["state"], n = "gone", n + 1
        _save(base, data)
    return n


def settle(base: Path, number: int, allowed: bool, run) -> dict:
    """run(item) -> what it said. Called when the user allows it."""
    with _lock:
        data = _load(base)
        item = next((x for x in data["items"] if x["id"] == number and x["state"] == "open"), None)
        if not item:
            raise ValueError("That is no longer on the list.")
        item["state"] = "running" if allowed else "no"
        _save(base, data)
    if allowed:
        try:
            item["result"], item["state"] = str(run(item))[:4000], "done"
        except Exception as exc:
            item["result"], item["state"] = str(exc)[:4000], "failed"
        with _lock:
            data = _load(base)
            for x in data["items"]:
                if x["id"] == number:
                    x.update(item)
            _save(base, data)
    _tell(base, item)
    return item


def _tell(base: Path, item: dict) -> None:
    from . import undo
    what = f"{item['name']} {str(item['args'].get('command') or item['args'].get('path') or '')[:300]}"
    said = {"done": "The user allowed it and it ran. Its answer: " + item["result"][:1500],
            "failed": "The user allowed it, but it failed: " + item["result"][:1500]}.get(item["state"], "The user said no. Do not do it.")
    undo.say(base, item["chat"], f"About number {item['id']} on the user's list ({what}): {said}")
