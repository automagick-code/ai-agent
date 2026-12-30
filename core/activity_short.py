"""The box beside the chat (his word 12-29 21:32: "entirely useless ... just a big long string"): a few lines that never get more, however long the job was. How many, and the names when there are only one or two; the whole story is the page Activity."""
from __future__ import annotations

import re
import time
from pathlib import PureWindowsPath

from . import activity_rules, activity_view

NAMES = 2                                             # so many are named, the rest is a number
DAYS = 7


def _few(names: list[str]) -> str:
    """One or two by name, more as a number: the column is narrow. The page shows the names when he rests on it."""
    return ", ".join(names) if len(names) <= NAMES else str(len(names))


def _site(r: dict) -> str:
    if r["tool"] == "browser":
        return r["subject"].lower().removeprefix("www.")
    m = re.search(r"https?://(?:www\.)?([^/\s:?#]+)", r["what"]) if r["tool"] == "web_fetch" else None
    return m[1].lower() if m else ""


def of(rows: list[dict]) -> dict:
    """{lines: [{name, says, all: names for the hint}], look: [{say, n, ids}], failed}. rows: judged lines, the newest first."""
    first = lambda xs: list(dict.fromkeys(x for x in xs if x))      # noqa: E731
    leaf = lambda p: PureWindowsPath(p).name                         # noqa: E731
    done = [r for r in rows if r["ok"]]
    sites, programs = first(_site(r) for r in done), first(r["subject"] for r in done if r["tool"] == "computer")
    files = {k: first(p for r in done for p in r["files"].get(k, [])) for k in ("made", "changed", "gone")}
    passing = set(files["made"]) & set(files["gone"])                # helpers it made and took away again
    made, gone = [p for p in files["made"] if p not in passing], [p for p in files["gone"] if p not in passing]
    changed = [p for p in files["changed"] if p not in files["made"] and p not in files["gone"]]
    searches, commands = sum(r["tool"] == "web_search" for r in done), sum(r["tool"] == "run_command" for r in rows)
    lines = []

    def line(name: str, says: str, names: list[str] = ()) -> None:
        if says:
            lines.append({"name": name, "says": says, "all": list(names)[:40]})
    line("Files", ", ".join(f"{len(x)} {word}" for x, word in ((made, "new"), (changed, "changed"), (gone, "deleted")) if x) + (f": {_few([leaf(p) for p in every])}" if 0 < len(every := [*made, *changed, *gone]) <= NAMES else ""), [*made, *changed, *gone])
    line("Websites", _few(sites), sites)
    line("Searches", str(searches) if searches else "")
    line("Programs", _few(programs), programs)
    line("Commands", str(commands) if commands else "")
    look: dict[str, dict] = {}
    for r in rows:
        if r["level"] == activity_rules.LOOK and not r["seen"] and r["why"]:
            code = r["why"][0]["code"]
            hit = look.setdefault(code, {"say": activity_rules.SAY[code], "n": 0, "ids": []})
            hit["n"], hit["ids"] = hit["n"] + 1, [*hit["ids"], r["id"]]
    return {"lines": lines, "look": sorted(look.values(), key=lambda x: -x["n"]), "failed": sum(not r["ok"] and "refused" not in r["tags"] for r in rows)}


def chat(base, number: str) -> dict:
    rows = activity_view._judged(base, activity_view._rows(base, "a.chat = ? AND a.at >= ?", (number, time.time() - DAYS * 86400))) if number else []
    return {**of(rows), "steps": len(rows)}
