"""THE DIARY: what the agent did, for him to read (his word 12-28 22:02: "a human readable log that says: went here, did this thing. But it needs to be not able to be lied about"). Built by the app from the rows of core/activity.py each time it is asked for. No model writes or changes a word of it.
A session = one reply, or replies of the same chat with less than half an hour between them. The words are in diary_say.py and diary_files.py, the websites' page in diary_sites.py, the model's own summary (off as it comes) in diary_model.py.
Time: a step lasts from its beginning to the beginning of the next one, for the model thinks in between. Not counted: more than ten minutes without a step, and waiting for his yes."""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime

from . import activity, activity_view, diary_files, diary_say, site_rules, timers

GAP, PAUSE, MOST = 1800, 600, 20_000                  # between two replies of one session; without a step; rows looked at in one go
NET = ("web_search", "web_fetch")
_ROWS = "SELECT a.id, a.run, a.chat, a.at, a.tool, a.what, a.subject, a.tags, a.codes, json_remove(a.files, '$.pic') files, a.base, a.ok, a.here, a.planned, a.allowed, a.more, a.undo, a.said, a.seen, a.began, a.waited, r.title, r.who, r.ended FROM acts a JOIN runs r ON r.run = a.run"


def rows(con: sqlite3.Connection, where: str = "1", values: tuple = (), most: int = MOST) -> list[dict]:
    """The newest first. Without the small pictures: they would make it slow."""
    out = [dict(r) for r in con.execute(f"{_ROWS} WHERE ({where}) AND a.chat != '{activity.TEST}' ORDER BY a.id DESC LIMIT {most}", values)]
    for r in out:
        r.update({k: json.loads(r[k] or "null") or ({} if k == "files" else []) for k in ("tags", "codes", "files")}, began=min(r["began"] or r["at"], r["at"]), waited=r["waited"] or 0, secs=0.0, site="", led="")
    return out


def site(host: str) -> str:
    """The website as it stands on his list."""
    return site_rules.whole(site_rules.entry(str(host or "")))


def _places(run: list[dict]) -> None:
    """On which website each step was, where a button led, and how long. run: the steps of one reply, the oldest first."""
    for r in run:
        if r["tool"] == "browser":
            now = site(r["subject"])
            r["site"] = site(diary_say.where(r["files"]["url"])) if r["files"].get("url") else now
            led = site(r["files"].get("led") or "") or now      # lines from before 12-28 had the website it led to as their own
            r["led"] = led if led and led != r["site"] else ""
    for r, after in zip(run, [*run[1:], None]):
        rest = after["began"] - r["at"] - after["waited"] if after else 0
        r["secs"] = r["at"] - r["began"] + (rest if 0 < rest <= PAUSE else 0)


def _groups(got: list[dict]) -> list[list[dict]]:
    runs: dict[str, list] = {}
    for r in sorted(got, key=lambda r: r["id"]):
        runs.setdefault(r["run"], []).append(r)
    out, last = [], {}
    for run in sorted(runs.values(), key=lambda x: x[0]["began"]):
        _places(run)
        before = last.get(run[0]["chat"]) if run[0]["chat"] and not run[0]["chat"].startswith(timers.MARK) else None
        if before and run[0]["began"] - run[0]["waited"] - before[-1]["at"] <= GAP:
            before += run
        else:
            out.append(run)
            last[run[0]["chat"]] = run
    return out


def long(secs: float) -> str:
    m = round(secs / 60)
    hours, left = divmod(m, 60)
    say = lambda n, what: f"{n} {what}{'s' if n > 1 else ''}" if n else ""
    return " ".join(filter(None, [say(hours, "hour"), say(left, "minute")])) or "less than a minute"


def clock(at: float) -> str:
    return datetime.fromtimestamp(at).strftime("%I:%M %p").lstrip("0")


def _parts(steps: list[dict]) -> list[dict]:
    """One part for each website and program, then the internet, files, commands and the rest."""
    refused = [r for r in steps if any(c["code"] == "refused" for c in r["codes"])]
    twice = {a["id"] for a, b in zip(steps, steps[1:]) if b in refused and a["tool"] == b["tool"] and diary_say.bad(a) and a not in refused}      # held back while it was running: it stands there two times
    did = [r for r in steps if r not in refused and r["id"] not in twice]
    out, spots = [], {}
    for r in did:
        if r["tool"] in ("browser", "computer"):
            spots.setdefault((r["tool"], r["site"] if r["tool"] == "browser" else r["subject"]), []).append(r)
    for (tool, name), rs in spots.items():
        url = next((r["files"]["url"] for r in reversed(rs) if r["files"].get("url")), "")
        if not (words := diary_say.place(rs)):
            continue                                  # nothing there came to anything
        out.append({"kind": "program" if tool == "computer" else "site" if name else "page", "name": name[:1].upper() + name[1:] if name and tool == "computer" else name or ("In the browser" if tool == "browser" else "Windows"), "long": long(sum(r["secs"] for r in rs)), "secs": sum(r["secs"] for r in rs), "url": url, "bits": words})
    other = [r for r in did if r["tool"] not in ("browser", "computer")]
    add = lambda kind, name, bits: out.append({"kind": kind, "name": name, "long": "", "secs": 0, "url": "", "bits": bits}) if bits else None
    add("net", "On the internet, not in your browser", diary_say.net([r for r in other if r["tool"] in NET]))
    add("files", "Files", diary_files.files(did))
    add("failed", "Did not work", diary_say.failed(did))
    ran = [r for r in other if r["tool"] == "run_command"]
    add("commands", "Commands", [diary_say.piece(diary_say.commands(ran), ran)] if ran else [])
    counts = diary_say.others(other)
    add("counts", "Also", counts)
    said = {i for b in counts for i in b["ids"]}
    add("rest", "Besides", diary_say.rest([r for r in other if r["tool"] not in (*NET, "run_command", "write_file", "edit_file", "delete") and r["id"] not in said]))
    add("refused", "Not allowed, so not done", diary_say._joined([(f"{diary_say.DEED.get(r['tool'], r['tool'].replace('_', ' '))}: {' '.join(r['what'].split())[:120]}", r) for r in refused]))
    return out


def session(steps: list[dict]) -> dict:
    first, last = steps[0], max(steps, key=lambda r: r["at"])
    secs, waited = sum(r["secs"] for r in steps), sum(r["waited"] for r in steps)
    parts = _parts(steps)
    return {"key": first["run"], "runs": list(dict.fromkeys(r["run"] for r in steps)), "last": max(r["id"] for r in steps), "chat": first["chat"], "who": first["who"], "at": first["began"], "end": last["at"], "began": clock(first["began"]), "secs": secs, "long": long(secs), "waited": long(waited) if waited >= 60 else "",
            "fors": list(dict.fromkeys(r["title"] for r in steps)), "away": first["who"] == "you" and any(not r["here"] for r in steps), "now": not last["ended"] and time.time() - last["at"] < PAUSE, "steps": len(steps), "seen": not any(r["level"] and not r["seen"] for r in steps), "look": sum(r["level"] == 2 and not r["seen"] for r in steps), "red": sum(b["red"] for p in parts for b in p["bits"]), "parts": parts}


def of(base, a: float, b: float, chat: str = "") -> tuple[list[dict], bool]:
    """(the sessions with a step between a and b, the newest first, each as a whole; is there more than was looked at?). Each keeps its rows under "rows"."""
    with activity.db(base) as con:
        got = rows(con, "a.at >= ? AND a.at < ?" + (" AND a.chat = ?" if chat else ""), (a - 86400, b + 86400, *([chat] if chat else [])))
    out = [{**session(g), "rows": g} for g in _groups(activity_view._judged(base, got))]
    return sorted((s for s in out if s["end"] >= a and s["at"] < b), key=lambda s: -s["end"]), len(got) == MOST


def part_line(p: dict) -> str:
    return f"{p['name']}{', ' + p['long'] if p['long'] else ''}: " + "; ".join(b["t"] for b in p["bits"]) + "."


def lines(s: dict) -> str:
    """The same as plain text: what the search looks through, and what the model may sum up."""
    head = f"{datetime.fromtimestamp(s['at']):%A, %B} {datetime.fromtimestamp(s['at']).day}, {s['began']}, {s['long']}" + (f", and {s['waited']} waiting for the user" if s["waited"] else "") + "."
    return "\n".join([head, "For: " + ", then ".join(f"\"{t}\"" for t in s["fors"]), *map(part_line, s["parts"])])


FILTERS = {"look": lambda s: s["look"], "red": lambda s: s["red"], "away": lambda s: s["who"] != "you" or s["away"], "timer": lambda s: s["who"] == "timer", **{k: (lambda s, k=k: any(p["kind"] in k.split("+") for p in s["parts"])) for k in ("site", "site+net", "program", "files", "commands", "failed", "refused")}}


def _home(base, chat: str) -> str:
    """The folder this job works in, "" = not known: so the page can say whether a file lies in it."""
    from . import home, projects
    try:
        number = projects._chats(base).get(chat)
        found = next((p["root_path"] for p in projects.listing() if p["id"] == number), "") if number else ""
    except Exception:                                 # no database here
        found = ""
    return str(found or home.work(base) or "")


def view(base, day: str = "", days: int = 1, find: str = "", kind: str = "", chat: str = "", most: int = 150, say: bool = False) -> dict:
    a, b = activity_view._span(day, days)
    found, cut = of(base, a, b, chat)
    words, fits = find.lower().split(), FILTERS.get(kind, lambda s: True)
    out = []
    for s in found:
        steps = s["rows"]
        if not fits(s) or words and not all(w in "\n".join([lines(s), *(r["what"] for r in steps), *(p for r in steps for k in ("made", "changed", "gone") for p in r["files"].get(k, []))]).lower() for w in words):
            continue
        out.append(s)
    if say:                                           # what the model said about them (core/diary_model.py)
        from . import diary_model
        diary_model.words(base, out[:most])
    for s in found:
        s.pop("rows")
        s["home"] = _home(base, s["chat"])
    return {"sessions": out[:most], "cut": cut or len(out) > most, "look": sum(s["look"] for s in found)}


def seen(base, runs: list, last: int) -> None:
    """He has read a session: all its steps up to the last one he saw."""
    with activity.db(base) as con:
        con.executemany("UPDATE acts SET seen=1 WHERE run=? AND id<=?", [(str(r), int(last)) for r in runs[:200]])


def one(base, key: str) -> dict:
    """The session that began with this reply, or has it in it."""
    with activity.db(base) as con:
        at = con.execute("SELECT min(at) a, max(at) b FROM acts WHERE run=?", (key,)).fetchone()
    s = next((s for s in of(base, at["a"], at["b"] + 1)[0] if key in s["runs"]), None) if at["a"] else None
    if not s:
        raise ValueError("That is not in the log any more.")
    return s


def steps(base, key: str) -> list[dict]:
    """All steps of a session as the page shows them, with their pictures."""
    runs = one(base, key)["runs"]
    marks = ",".join("?" * len(runs))
    return sorted(activity_view._judged(base, activity_view._rows(base, f"a.run IN ({marks})", tuple(runs))), key=lambda r: r["id"])
