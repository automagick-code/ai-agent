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
       "change_important": "Changed an important file outside your projects", "change_project": "Changed an important file inside a project", "made_out": "Left a new file outside its folders", "secret": "Read a file with keys or passwords", "send": "Sent something out", "install": "Installed or removed a program", "packages": "Added or removed code libraries",
       "admin": "Admin command", "registry": "Changed the Windows registry", "power": "Shut down, format or partition", "self": "Changed Symphony's settings files directly, not through its settings", "stop": "Stopped a program it did not start", "discard": "Threw work in Git away",
       "setting": "Changed one of Symphony's settings, with your yes", "timer": "Changed your timed jobs", "program": "Used a program with mouse and keyboard", "program_first": "Used a program with mouse and keyboard that it never used before", "site_deed": "On a website it paid, sent, deleted or confirmed something, or made an account", "site": "Did something on a website", "site_first": "Worked on this website for the first time",
       "live": "Opened a program or a page", "guard": "The security bot allowed it, you were not asked", "password": "Filled in a password", "refused": "Was not allowed to do this",
       "alone": "A timed job could not do a step, because nobody was there to say yes"}
NAME = {"gone_other": "Foreign deletion", "gone_important": "Important deletion", "lost": "Irreversible", "change_out": "Outside change", "change_system": "System change", "change_important": "Important change", "change_project": "Project change", "made_out": "Outside file", "secret": "Secrets read", "send": "Sent out",
        "install": "Installation", "packages": "Code libraries", "admin": "Admin command", "registry": "Registry change", "power": "Shut down", "self": "App settings", "stop": "Program stopped", "discard": "Git discard", "setting": "Setting changed", "timer": "Job changed", "program": "Program used", "program_first": "New program",
        "site_deed": "Website action", "site": "Website used", "site_first": "New website", "live": "Program opened", "guard": "Bot approval", "password": "Password used", "refused": "Refused", "alone": "Missed approval"}      # on the page of these rules; the whole sentence stands behind the i
HARD = {"gone_other", "gone_important", "lost", "change_system", "secret", "send", "install", "admin", "registry", "power", "self", "discard", "password"}
PLANNED = {"program", "program_first", "site", "site_first", "live"}      # part of the job when his words, his job flow or his timed job name it
CHOICES = ("always", "unasked", "never")              # his choice for each reason (12-29 20:34: "is that configurable somewhere"): red always, only when he did not ask for it, or never
QUIET = {"refused", "site", "site_first"}                                  # a reason worth knowing, never more
SCOPES = ("job", "folder", "program", "site", "all")
BAD_PLACES = ("userdata", "programs", "windows", "secrets")


def usual(code: str) -> str:
    """timer: every job stands on the page Timed jobs anyway, so it is not red by itself."""
    return "always" if code in HARD or code == "alone" else "never" if code in QUIET or code in ("timer", "change_project") else "unasked"


def chosen(base) -> dict[str, str]:
    """{reason: always, unasked or never}, his choices over the usual ones."""
    own = store(base).load().get("when")
    own = own if isinstance(own, dict) else {}
    return {code: own[code] if own.get(code) in CHOICES else usual(code) for code in SAY}


def choose(base, code: str, how: str) -> None:
    """how "" = as usual again."""
    if code not in SAY or how and how not in CHOICES:
        raise ValueError("That can not be chosen.")
    store(base).change(lambda d: {"when": {**{k: v for k, v in (d.get("when") or {}).items() if k != code}, **({code: how} if how else {})}})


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


def level(row: dict, own: list[dict], gone_later: set[str], when: dict | None = None) -> tuple[int, list[dict]]:
    """(level, the reasons that count). when: what chosen() gives. Asked for = he sat there, or his words, the job flow or the timed job name it. gone_later: files that were made and deleted again in the same job."""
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
    how = lambda code: (when or {}).get(code) or usual(code)      # noqa: E731
    count = [r for r in left if how(r["code"]) == "always" or how(r["code"]) == "unasked" and alone and not (row["planned"] and (r["code"] in PLANNED or r["code"] in HARD))]
    if count and row["allowed"] != "you":
        return LOOK, left
    return (KNOW if left or row["base"] else ROUTINE), left
