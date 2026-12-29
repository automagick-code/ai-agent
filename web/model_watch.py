"""The daily look for something newer than his models (core/model_news.py): the same file made again, and a newer version of the family. Only in his own copy, on the side, and it rests while a chat works.
Setting race.newer: off, tell, switch (fetch, test, and use it when it is as good or better)."""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from core import hf, model_news, race, race_pick, turns, updates, which_copy
from core.options import Options

DAY, REST, BREATH = 86400, 5, .01
log = logging.getLogger("web")
_busy = {"looking": False}


def how(app) -> str:
    return Options(app.settings.load())("race.newer")


def _rest() -> None:
    time.sleep(BREATH)
    while any(not str(c).startswith("try") for c in turns.line()):                               # a chat works: the disk is his
        time.sleep(REST)


def _tell(app, text: str) -> None:
    """One line under General, Updates, said once; the rest stands on the page Model management."""
    if text not in model_news.store(app.base).load()["told"]:
        model_news.store(app.base).change(lambda d: {"told": [*d["told"], text][-50:]})
        updates.say(app, text + " See Models, Model management.")


def _files(app) -> tuple[int, int]:
    """(new ones, could not be looked at)"""
    n = missed = 0
    for m in app.get_scan()["models"]:
        if m.get("source") != "hub":
            continue
        try:
            page = model_news.there(m["id"])
        except (ValueError, OSError):
            missed += 1
            continue
        for q in m["quants"]:
            d = model_news.store(app.base).load()
            row = d["rows"].get(q["key"]) or {}
            if row.get("state") in ("getting", "testing"):
                continue
            try:
                got = model_news.changed(app.base, q["path"], page, _rest)
            except OSError as exc:
                log.info("newer: %s: %s", q["key"], exc)
                continue
            if not got or got["oid"] in d["no"].get(q["key"], []):
                if row.get("state") == "found":
                    model_news.drop(app.base, q["key"])
                continue
            if row.get("oid") == got["oid"] and row.get("state") in ("found", "worse"):
                continue
            if row.get("state") == "in" and any(Path(p).is_file() for p in row.get("old") or []):      # first he decides about the one before, else that file would be forgotten on the disk
                model_news.put(app.base, q["key"], more=True)
                continue
            size = next((x["quant"] for x in hf.repo_info(m["id"])["quants"] if any(f["name"] == got["name"] for f in x["files"])), "")
            if not size:
                continue
            model_news.drop(app.base, q["key"])
            model_news.put(app.base, q["key"], state="found", repo=m["id"], quant=size, sha=page["sha"], label=f"{m['name']} {q['quant']}", at=time.time(), **got, **model_news.about(m["id"], got["name"]))
            n += 1
            _tell(app, f"{m['name']} {q['quant']}: its maker has put up a new file.")
    return n, missed


def _families(app) -> int:
    from . import idle_tests, race_run
    best: dict[str, tuple] = {}
    for m in app.get_scan()["models"]:
        gen = model_news.race_chance.generation(m["name"]) if idle_tests.talks(m) else None
        if gen and gen[1] > best.get(gen[0], (0,))[0]:
            best[gen[0]] = (gen[1], m)
    have = race.had(app.base) | {race_pick.family(r["repo"]) for r in race.rows(app.base) if r["state"] != "found"}
    card, ram = race_run.room()
    star, n = app.settings.load().get("starred", ""), 0
    for _gen, m in best.values():
        got = model_news.newer(m["name"], m["id"], have, card, ram)
        if not got:
            continue
        old = next((r for r in race.rows(app.base) if r["repo"] == got["repo"]), None)
        than = next((q["key"] for q in m["quants"] if q["key"] == star), m["quants"][0]["key"])
        race.put(app.base, got["repo"], follows=than, place=-1, chance=f"A newer version of your {m['name']}", made_of=got.get("base") or "", **{k: got[k] for k in ("quant", "gb", "why", "slow", "moe", "made", "downloads", "license", "params")}, **({"go": True} if how(app) == "switch" and not old else {}))
        n += not old
        _tell(app, f"{model_news.race_chance.name_of(got['repo'])} is out, a newer version of your {m['name']}.")
    return n


def look(app) -> None:
    n, missed = _files(app)
    try:
        n += _families(app)
        soon = False
    except (ValueError, OSError):
        soon = True
    model_news.looked(app.base, (f"{n} new." if n else "Nothing newer.") + (f" {missed} pages did not answer, the app looks again in an hour." if missed or soon else ""), bool(missed or soon))


def look_soon(app) -> None:
    if _busy["looking"]:
        return
    _busy["looking"] = True

    def work() -> None:
        try:
            look(app)
        except Exception as exc:
            log.exception("looking for newer models")
            model_news.looked(app.base, f"It could not look: {str(exc)[:200]}", True)
        finally:
            _busy["looking"] = False
    threading.Thread(target=work, daemon=True).start()


def tick(app) -> None:
    """Called with the other update checks (web/api_updates.py loop)."""
    if which_copy.workshop(app.base) or how(app) == "off":
        return
    first = updates.store(app).load()["first"]
    if first and time.time() > first + DAY and time.time() > model_news.store(app.base).load()["looked"] + DAY:
        look_soon(app)
