"""THE DIARY, WEBSITE BY WEBSITE (his word 12-28 22:02: "it spent X amount of time on a website and it did this, that and the other thing ... then I could look back through how many websites it went to"). One visit = one website in one session of core/diary.py.
When the lines of the log are cleaned up (activity.days), only the bare numbers of each visit stay in the table visits: which website, when, how long."""
from __future__ import annotations

import time

from . import activity, diary, diary_say

WEEK = 7 * 86400
_kept: dict[str, tuple] = {}                          # so that the page does not count it all anew each time: base -> (last step, first step, when, all of it)


def _visits(steps: list[dict]) -> list[dict]:
    """The websites of one session, without words."""
    out: dict[str, dict] = {}
    for r in steps:
        if r["site"] and not (r["what"].startswith("tried to open") or diary_say.bad(r) and r["what"].startswith("opened")):      # it did not get there
            v = out.setdefault(r["site"], {"site": r["site"], "at": r["began"], "secs": 0.0, "key": steps[0]["run"]})
            v["secs"] += r["secs"]
    return list(out.values())


def _all(base) -> dict:
    """{visits: all of them, read: websites it read without his browser this week}."""
    with activity.db(base) as con:
        ends = con.execute("SELECT max(id) a, min(id) b, (SELECT count(*) FROM visits) c FROM acts").fetchone()
        mark = (ends["a"], ends["b"], ends["c"])
        if (old := _kept.get(str(base))) and old[0] == mark:
            return old[1]
        got = diary.rows(con, most=200_000)
        gone = [{**dict(r), "key": ""} for r in con.execute("SELECT site, at, secs FROM visits")]
    here = [v for g in diary._groups(got) for v in _visits(g)]
    now = {"visits": sorted(here + gone, key=lambda v: -v["at"]), "read": [(diary_say.where(r["what"]), r["at"]) for r in got if r["tool"] == "web_fetch" and not diary_say.bad(r)]}
    _kept[str(base)] = (mark, now)
    return now


def overview(base) -> dict:
    """For the top of the list: this week; and for each website how often, how long and when last."""
    d, since, sites = _all(base), time.time() - WEEK, {}
    week = [v for v in d["visits"] if v["at"] >= since]
    for v in d["visits"]:
        s = sites.setdefault(v["site"], {"n": 0, "secs": 0.0, "at": v["at"]})
        s["n"], s["secs"], s["at"] = s["n"] + 1, s["secs"] + v["secs"], max(s["at"], v["at"])
    for s in sites.values():
        s["long"] = diary.long(s.pop("secs"))
    n, read = len({v["site"] for v in week}), len({host for host, at in d["read"] if at >= since})
    return {"week": {"sites": n, "long": diary.long(sum(v["secs"] for v in week)) if n else "", "read": read}, "sites": sites}


def visits(base, name: str, most: int = 60) -> dict:
    """The visits to one website, the newest first, each with what it did there in one sentence."""
    mine = [v for v in _all(base)["visits"] if v["site"] == name]
    shown = [v for v in mine if v["key"]][:most]
    out = []
    if shown:
        found, _cut = diary.of(base, min(v["at"] for v in shown), time.time() + 1)
        for s in found:
            if p := next((p for p in s["parts"] if p["kind"] == "site" and p["name"] == name), None):
                steps = [r for r in s["rows"] if r["site"] == name]
                out.append({"at": min(r["began"] for r in steps), "key": s["key"], "long": p["long"], "url": p["url"], "bits": p["bits"], "chat": s["chat"], "who": s["who"], "fors": s["fors"]})
    out = sorted(out, key=lambda v: -v["at"])[:most]
    return {"name": name, "visits": out, "more": max(0, len(mine) - len(out)), "bare": sum(not v["key"] for v in mine)}


def clean_up(base, con, old: float) -> None:
    """Sessions that ended before old leave the log. Called by activity.tidy, with its database open."""
    marks = lambda x: ",".join("?" * len(x))
    for g in diary._groups(diary.rows(con, "a.at < ?", (old + 86400,), -1)):
        if max(r["at"] for r in g) < old:
            runs = list(dict.fromkeys(r["run"] for r in g))
            con.executemany("INSERT INTO visits VALUES (?,?,?)", [(v["site"], v["at"], v["secs"]) for v in _visits(g)])
            for i in range(0, len(runs), 500):
                for table in ("acts", "runs", "says"):
                    con.execute(f"DELETE FROM {table} WHERE run IN ({marks(runs[i:i + 500])})", runs[i:i + 500])
    con.execute("DELETE FROM runs WHERE began < ? AND run NOT IN (SELECT run FROM acts)", (old,))
