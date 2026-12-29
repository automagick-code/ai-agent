"""Fetches the lists of websites (site_feeds.py) into the app (site_lists.py), one after the other: on his click, and after that by itself, warning lists each day and the ranking each month.
What does not come, or comes broken, changes nothing: the list from before goes on counting, and the page says what went wrong."""
from __future__ import annotations

import logging
import threading
import time

from . import site_feeds as feeds_
from .site_lists import change, feeds, names_of, path_of, state, write

DAY, AGAIN = 86400, 4 * 3600                          # AGAIN: so long after a failure it is tried once more
_lock = threading.Lock()
now = {"on": False, "id": "", "got": 0, "size": 0, "stop": False}


class Stopped(Exception):
    pass


def _note(base, id_: str, **more) -> None:
    change(base, lambda d: {"got": {**d["got"], id_: {**d["got"].get(id_, {}), **more}}})


def fetch(base, f: dict, his: bool = False) -> None:
    """One list. his: he pressed the button, then a list that became much shorter is taken too."""
    def step(got: int, size: int) -> None:
        now.update(got=got, size=size)
        if now["stop"]:
            raise Stopped("Stopped.")
    id_, old = f["id"], state(base)["got"].get(f["id"], {})
    have = len(names_of(base, id_)[0])
    now.update(id=id_, got=0, size=0)
    try:
        got = feeds_.fetch(f["urls"], old.get("tag", "") if have else "", step)
        if got is None:
            return _note(base, id_, at=time.time(), tried=time.time(), error="")
        names = feeds_.read(got[0], f["kind"], f["least"])
        if have and not his and len(names) < have / 2:
            raise feeds_.Broken(f"it has only {len(names):,} websites now, before it had {have:,}")
        step(len(got[0]), len(got[0]))
        write(base, id_, names, f["kind"] == "rank")
        _note(base, id_, at=time.time(), tried=time.time(), error="", n=len(names), mb=round(len(got[0]) / 1e6, 2), tag=got[1][:200])
    except Stopped:
        raise
    except (OSError, ValueError) as exc:
        said = str(exc).rstrip(".")[:200]
        _note(base, id_, tried=time.time(), error=f"Not fetched: {said}." + (" The one from before still counts." if have else ""))


def due(base) -> list[dict]:
    d, at = state(base), time.time()
    out = []
    for f in feeds(base):
        g = d["got"].get(f["id"], {})
        old = not path_of(base, f["id"]).is_file() or at - g.get("at", 0) >= f["days"] * DAY - 3600
        if f["id"] not in d["off"] and old and (not g.get("error") or at - g.get("tried", 0) > AGAIN):
            out.append(f)
    return out


def update(base, rows: list[dict], his: bool = False) -> bool:
    """One after the other, on the side. False = it is already at it."""
    with _lock:
        if now["on"]:
            return False
        now.update(on=True, stop=False, id="", got=0, size=0)

    def work() -> None:
        try:
            for f in rows:
                fetch(base, f, his)
        except Stopped:
            pass
        except Exception:
            logging.getLogger("web").exception("lists of websites")
        finally:
            now.update(on=False, id="")
    threading.Thread(target=work, daemon=True).start()
    return True


def loop(app) -> None:
    """The app's own thread. Does nothing before he pressed the button once."""
    time.sleep(90)
    while True:
        try:
            if state(app.base)["auto"] and (rows := due(app.base)):
                update(app.base, rows)
        except Exception:
            logging.getLogger("web").exception("lists of websites")
        time.sleep(1200)


def clear(base) -> None:
    """Back to how it was before the first click: nothing is kept, nothing is fetched by itself. His own addresses stay."""
    now["stop"] = True
    for f in feeds(base):
        path_of(base, f["id"]).unlink(missing_ok=True)
    change(base, lambda d: {"auto": False, "got": {}})
