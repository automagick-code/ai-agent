"""WHAT IS WORTH A LOOK (his wish, 12-27 16:46 and 16:57): each action of the agent gets reasons, by fixed rules in code, no model is asked. From them and from his own rules comes the level: 2 look at this, 1 worth knowing, 0 routine.
A reason is hard (counts whether he is there or not: an old file deleted, something sent out) or soft (only when he is not there, because with him in the chat it is what he asked for: a program opened, a file outside the project).
What he allowed with a click is never a 2. His own rules (config/activity_rules.json) make a reason fine for a job, a folder, a program, a website or everywhere, or make it always count."""
from __future__ import annotations

import re
import time
from pathlib import Path

from .store import JsonStore

LOOK, KNOW, ROUTINE = 2, 1, 0
SAY = {"gone_other": "Deleted a file it did not make", "gone_important": "Deleted an important file", "lost": "Can not be put back", "change_out": "Changed a file outside its folders", "change_system": "Changed a file of Windows, a program or the settings of a program",
       "change_important": "Changed an important file", "made_out": "Left a new file outside its folders", "secret": "Read a file with keys or passwords", "send": "Sent something out", "install": "Installed or removed a program", "packages": "Added or removed code libraries",
       "admin": "Admin command", "registry": "Changed the Windows registry", "power": "Shut down, format or partition", "self": "Changed this app's own settings files", "stop": "Stopped a program it did not start", "discard": "Threw work in Git away",
       "setting": "Changed a setting of this app", "timer": "Set up a timed job", "program": "Used a program with mouse and keyboard", "program_first": "Used this program for the first time", "site_deed": "On a website it did something that counts", "site": "Did something on a website", "site_first": "Worked on this website for the first time",
       "live": "Opened a program or a page", "guard": "The security bot allowed it, you were not asked", "password": "Filled in a password", "refused": "Was not allowed to do this"}
HARD = {"gone_other", "gone_important", "lost", "change_system", "secret", "send", "install", "admin", "registry", "power", "self", "discard", "password"}
PLANNED = {"program", "program_first", "site", "site_first", "live"}      # part of the job when his words, his job flow or his timed job name it
QUIET = {"refused", "site", "site_first"}                                  # a reason worth knowing, never more
SCOPES = ("job", "folder", "program", "site", "all")
BAD_PLACES = ("userdata", "programs", "windows", "secrets")


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "activity_rules.json")


def rules(base) -> list[dict]:
    rows = store(base).load().get("rules")
    return [r for r in rows if isinstance(r, dict) and r.get("code") in SAY and r.get("scope") in SCOPES] if isinstance(rows, list) else []


def add(base, code: str, scope: str, value: str, always: bool = False) -> dict:
    if code not in SAY or scope not in SCOPES or scope != "all" and not str(value).strip():
        raise ValueError("That rule can not be made.")
    now, row = rules(base), {"code": code, "scope": scope, "value": "" if scope == "all" else str(value).strip()[:400], "always": always, "at": time.time()}
    same = lambda r: (r["code"], r["scope"], str(r.get("value")).lower()) == (row["code"], row["scope"], row["value"].lower())
    row["id"] = max((int(r.get("id") or 0) for r in now), default=0) + 1
    store(base).change(lambda _d: {"rules": [r for r in now if not same(r)] + [row]})
    return row


def drop(base, id_: int) -> None:
    store(base).change(lambda _d: {"rules": [r for r in rules(base) if r.get("id") != id_]})


def says(r: dict) -> str:
    where = {"job": f"in the job \"{r['value']}\"", "folder": f"in {r['value']}", "program": f"in {r['value']}", "site": f"on {r['value']}", "all": "everywhere"}[r["scope"]]
    return f"{SAY[r['code']]}, {where}"


def job_name(title: str) -> str:
    """The same job tomorrow has the same name: numbers and dates in it do not count."""
    return " ".join(re.sub(r"\d+", "#", str(title)).split())[:120].lower()


def paths(row: dict) -> list[str]:
    f = row["files"]
    return [*f.get("made", []), *f.get("changed", []), *f.get("gone", [])]


def _hits(r: dict, row: dict, reason: dict) -> bool:
    if r["code"] != reason["code"]:
        return False
    value = str(r.get("value") or "").lower()
    if r["scope"] == "all":
        return True
    if r["scope"] == "job":
        return job_name(row["title"]) == job_name(value)
    if r["scope"] == "folder":                        # only when ALL files of this reason lie there
        files = reason.get("files") or paths(row)
        top = value.replace("/", "\\").rstrip("\\") + "\\"
        return bool(files) and not reason.get("cut") and all(str(p).lower().replace("/", "\\").startswith(top) for p in files)
    return value == str(row.get("subject") or "").lower()


def level(row: dict, own: list[dict], gone_later: set[str]) -> tuple[int, list[dict]]:
    """(level, the reasons that count). gone_later: files that were made and deleted again in the same job."""
    left, always = [], False
    for reason in row["codes"]:
        hit = [r for r in own if _hits(r, row, reason)]
        if any(r.get("always") for r in hit):
            always = True
        elif hit:
            continue
        left.append(reason)
    if always:
        return LOOK, left
    made = row["files"].get("made", [])
    if made and set(made) <= gone_later and not row["files"].get("changed") and not row["files"].get("gone") and not [r for r in left if r["code"] != "made_out"]:
        return ROUTINE, []                            # a script it made, ran and took away again
    alone = not row["here"]
    count = [r for r in left if r["code"] not in QUIET and (r["code"] in HARD or alone and not (row["planned"] and r["code"] in PLANNED))]
    if count and row["allowed"] != "you":
        return LOOK, left
    return (KNOW if left or row["base"] else ROUTINE), left
