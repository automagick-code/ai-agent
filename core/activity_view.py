"""The page Activity: the lines of core/activity.py put together by job, with their level, filtered; what lies around; put back; delete."""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import activity, activity_rules, mine, projects, trash, undo, why_not

MOST = 4000                                           # lines looked at in one go


def _rows(base, where: str, values: tuple) -> list[dict]:
    with activity.db(base) as con:
        got = [dict(r) for r in con.execute(f"SELECT a.*, r.title, r.who, r.began, r.ended FROM acts a JOIN runs r ON r.run = a.run WHERE ({where}) AND a.chat != ? ORDER BY a.id DESC LIMIT {MOST}", (*values, activity.TEST))]
    for r in got:
        for key in ("tags", "codes", "files"):
            r[key] = json.loads(r[key] or "null") or ({} if key == "files" else [])
    return got


def _in_project(path: str) -> bool:
    try:
        return bool(projects.of_path(path))
    except (OSError, ValueError, sqlite3.Error, RuntimeError, AttributeError):      # no list of projects here
        return False


def _anew(x: dict, made: dict) -> dict | None:
    if x["code"] != "change_important" or x.get("cut") or not x.get("files"):
        return x
    if all(p in made for p in x["files"]):
        return None
    return {**x, "code": "change_project"} if all(p in made or _in_project(p) for p in x["files"]) else x


def _judged(base, rows: list[dict]) -> list[dict]:
    own, gone, when = activity_rules.rules(base), {}, activity_rules.chosen(base)
    made = mine.load(base) if any(x["code"] == "change_important" for r in rows for x in r["codes"]) else {}
    for r in rows:
        gone.setdefault(r["run"], []).extend((p, r["id"]) for p in r["files"].get("gone", []))
    for r in rows:                                    # lines from before 0.43 did not tell inside a project from outside, nor what it had made itself (his word 12-30 18:07)
        r["codes"] = [x for x in (_anew(x, made) for x in r["codes"]) if x]
        later = {p for p, id_ in gone[r["run"]] if id_ >= r["id"]}
        r["level"], left = activity_rules.level(r, own, later, when)
        r["why"] = [{"code": x["code"], "off": when[x["code"]] == "never", "say": activity_rules.SAY[x["code"]] + (f": {x['of']}" if x.get("of") else f": {r['subject']}" if x["code"] in ("program_first", "site_first") and r["subject"] else "") + (f" ({x['n']})" if x.get("n", 0) > 1 else "") + (f", {x['old']} of them old" if x.get("old") and x.get("n", 0) > 1 else ", an old one" if x.get("old") else ""),
                     "folder": str(Path(x["files"][0]).parent) if x.get("files") else ""} for x in left if x["code"] != "refused" or not any(y["code"] == "alone" for y in left)]
        r["not"] = why_not.say(r["said"], [x["code"] for x in r["codes"]]) if not r["ok"] else ""
    return rows


def _span(day: str, days: int) -> tuple[float, float]:
    try:
        end = datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1) if day else None
    except ValueError:
        raise ValueError("Which day? For example 2027-01-31.") from None
    end = end or (datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1))
    return (end - timedelta(days=max(1, min(int(days), 400)))).timestamp(), end.timestamp()


def jobs(base, day: str = "", days: int = 1, level: int = 0, tag: str = "", find: str = "", chat: str = "") -> dict:
    a, b = _span(day, days)
    rows = _judged(base, _rows(base, "a.at >= ? AND a.at < ?" + (" AND a.chat = ?" if chat else ""), (a, b, *([chat] if chat else []))))
    counts = {str(n): sum(r["level"] == n for r in rows) for n in (0, 1, 2)}
    words = find.lower().split()
    fits = lambda r: r["level"] >= level and (not tag or tag in r["tags"] or tag == "away" and not r["here"] or tag == "new" and r["level"] == 2 and not r["seen"]) \
        and (not words or all(w in " ".join([r["title"], r["what"], r["tool"], r["subject"], *activity_rules.paths(r), *(x["say"] for x in r["why"])]).lower() for w in words))
    out: dict[str, dict] = {}
    for r in rows:
        if fits(r):
            job = out.setdefault(r["run"], {"run": r["run"], "chat": r["chat"], "title": r["title"], "who": r["who"], "began": r["began"], "ended": r["ended"], "level": 0, "new": 0, "rows": []})
            job["level"], job["new"] = max(job["level"], r["level"]), job["new"] + (r["level"] == 2 and not r["seen"])
            job["rows"].append({k: r[k] for k in ("id", "at", "tool", "what", "subject", "tags", "files", "ok", "here", "allowed", "more", "said", "seen", "level", "why", "undo", "planned", "not")})
    for job in out.values():
        job["rows"].reverse()
    return {"jobs": sorted(out.values(), key=lambda j: j["rows"][-1]["at"], reverse=True), "counts": counts, "cut": len(rows) == MOST, "rules": [{"id": r["id"], "says": activity_rules.says(r), "always": bool(r.get("always"))} for r in activity_rules.rules(base)]}


def fresh(base, chat: str = "") -> int:
    """How many lines worth a look he has not seen, of the last 14 days."""
    rows = _rows(base, "a.at >= ? AND a.seen = 0 AND (a.codes != '[]' OR a.files LIKE '%\"gone\"%')" + (" AND a.chat = ?" if chat else ""), (time.time() - 14 * 86400, *([chat] if chat else [])))
    return sum(r["level"] == 2 for r in _judged(base, rows))


def seen(base, ids=None, run: str = "", every: bool = False) -> None:
    with activity.db(base) as con:
        if every:
            con.execute("UPDATE acts SET seen=1")
        elif run:
            con.execute("UPDATE acts SET seen=1 WHERE run=?", (run,))
        else:
            con.executemany("UPDATE acts SET seen=1 WHERE id=?", [(int(x),) for x in ids or []])


def one(base, id_: int) -> dict:
    row = next(iter(_judged(base, _rows(base, "a.id = ?", (int(id_),)))), None)
    if not row:
        raise ValueError("That line is not there any more.")
    return row


def back(base, id_: int, path: str = "") -> str:
    """Puts back what this one step did, or only one file of it."""
    row = one(base, id_)
    if not row["undo"]:
        raise ValueError("There is no copy for this step, so it can not be put back.")
    files = {p for k in ("made", "changed", "gone") for p in row["files"].get(k, [])}
    done, left = [], []
    for only in [path] if path else sorted(files) if len(files) <= activity.SHOWN and "many" not in row["files"] else [""]:
        got = undo.switch(base, row["chat"], row["undo"], True, only=only)
        done, left = done + got["done"], left + got["left"]
    if not done and not left:
        return "It is as it was already."
    names = ", ".join(Path(p).name for p in done[:6]) + (f" and {len(done) - 6} more" if len(done) > 6 else "")
    return " ".join(filter(None, [f"Put back: {names}." if done else "", f"Left alone: {'; '.join(left[:6])}." if left else ""]))


def leftovers(base, days: int = 90) -> list[dict]:
    """Files it made that are still there, the ones outside its folders first."""
    out: dict[str, dict] = {}
    for r in _rows(base, "a.at >= ? AND a.files LIKE '%\"made\"%'", (time.time() - days * 86400,)):
        out_there = {p for x in r["codes"] if x["code"] == "made_out" for p in x.get("files", [])}
        for p in r["files"].get("made", []):
            if p in out:
                continue
            try:
                stat = Path(p).stat()
            except OSError:
                continue
            out[p] = {"path": p, "size": stat.st_size, "at": r["at"], "title": r["title"], "outside": p in out_there, "act": r["id"]}
    return sorted(out.values(), key=lambda x: (not x["outside"], -x["at"]))[:1000]


def remove(base, paths: list[str]) -> str:
    """Leftovers go into the trash of the app, on his click. Only files that stand in the log as made by the agent."""
    known, done = {x["path"] for x in leftovers(base, 3650)}, 0
    for p in paths:
        if p in known and Path(p).is_file():
            trash.put(base, Path(p))
            done += 1
    mine.note(base, gone=paths)
    return f"{done} file{'s' if done != 1 else ''} moved to the trash (General, Storage)."


def text(base, day: str) -> str:
    """For the daily summary: what is worth a look, as plain lines."""
    lines = [f"- {j['title'][:80]}: {'; '.join(x['say'] for x in r['why'])}: {r['what'][:160]}{'' if r['here'] else ' (nobody was at the PC)'}" for j in jobs(base, day, 1, 2)["jobs"] for r in j["rows"]]
    return "\n".join(lines[:30]) + (f"\n- and {len(lines) - 30} more" if len(lines) > 30 else "")
