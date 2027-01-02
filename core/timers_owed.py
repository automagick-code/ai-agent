"""TIMED JOBS WHOSE TIME HAS COME BUT THAT ARE NOT DONE (12-31 20:34: his job of 8 PM never ran and nothing said why). Before, a job counted as done for the day the moment its time came; was the app restarted while it waited or worked, it was lost without a word.
Now it stays in config/timers.json under "owed" until it has ended. After a restart it runs again, once more at most: a job that brings the app down must not do so for ever. state(): what each of them waits for, for the page."""
from __future__ import annotations

import time
from datetime import datetime

KINDS, TRIES = ("work", "watch"), 2
here: dict = {"why": {}, "skip": set()}               # id -> what it waits for; ids he stopped while they waited


def note(d: dict, e: dict, at: float) -> dict:
    """due() has taken e: written down in the same moment as its next time. Returns e with the number of this debt."""
    if e["do"] in KINDS:
        e = {**e, "owed": f"{e['id']}-{int(at)}"}
        d.setdefault("owed", []).append({**e, "at": at, "tries": 0})
    return e


def begin(base, e: dict) -> None:
    _each(base, lambda o: o.update(tries=o["tries"] + 1) if o["owed"] == e.get("owed") else None)


def done(base, e: dict) -> None:
    here["why"].pop(e["id"], None)
    here["skip"].discard(e["id"])
    if e.get("owed"):
        _each(base, lambda o: o["owed"] == e["owed"])


def _each(base, what) -> None:
    from . import timers
    with timers._lock:
        d = timers._load(base)
        d["owed"] = [o for o in d.get("owed") or [] if what(o) is not True]
        timers._save(base, d)


def left(base) -> list[dict]:
    """At the start of the app: what was cut off. Tried twice already: he is told, and it ends there."""
    from . import job_form, timers
    if not timers.file(base).is_file():
        return []
    with timers._lock:
        d = timers._load(base)
        kept = {r["id"]: r for r in d["rows"]}
        rows = [o for o in d.get("owed") or [] if o.get("kind") == "once" or o.get("once") or kept.get(o["id"], {}).get("on")]      # removed or switched off meanwhile: no
        over = [o for o in rows if o["tries"] >= TRIES]
        d["owed"] = [o for o in rows if o not in over]
        timers._save(base, d)
    for o in over:
        timers.tell(base, job_form.home(o), f"**{job_form.name(o)}**\n\nIt was cut off twice because the app closed while it worked, so it is not tried again. \"Do it now\" {timers.stands(base, o)} starts it.", job_form.name(o), phone=o.get("phone"), named=job_form.name(o), job=o["id"])
    return [{**{k: v for k, v in o.items() if k not in ("at", "tries")}, "late": max(1, int((time.time() - o["at"]) / 60)), "cut": o["tries"] > 0} for o in d["owed"]]


def state(base) -> list[dict]:
    """[{id, name, since, why}]: whose time has come and that do not work yet. Also those the clock has not taken, because a job is at work."""
    from . import job_form, timers, turns
    if not timers.file(base).is_file():
        return []
    with timers._lock:
        d = timers._load(base)
    at_work, now = {r["chat"][len(timers.MARK):].split("-")[0] for r in turns.working() if r["chat"].startswith(timers.MARK)}, datetime.now().timestamp()
    rows = {o["id"]: (o, o["at"]) for o in d.get("owed") or []} | {r["id"]: (r, r["next"]) for r in d["rows"] if r.get("on", True) and r["do"] in KINDS and r["next"] <= now}
    return [{"id": i, "name": job_form.name(e), "home": job_form.home(e), "since": at, "why": here["why"].get(i) or ("waits for the timed job before it" if at_work else "starts in a moment")} for i, (e, at) in rows.items() if str(i) not in at_work]


def skip(base, number) -> bool:
    """He stops one that still waits."""
    from . import timers
    if not any(str(r["id"]) == str(number) for r in state(base)):
        return False
    with timers._lock:
        d = timers._load(base)
        mine = [o for o in d.get("owed") or [] if str(o["id"]) == str(number)]
        d["owed"] = [o for o in d.get("owed") or [] if o not in mine]
        for r in d["rows"]:                           # not taken yet: this time is left out
            if str(r["id"]) == str(number) and r["next"] <= time.time() and r["kind"] != "once":
                r["next"] = timers.upcoming(r, datetime.now()).timestamp()
        timers._save(base, d)
    if mine:
        here["skip"].add(mine[0]["id"])
    return True
