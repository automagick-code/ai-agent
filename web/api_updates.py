"""Updates: the clock (once a day look and fetch, at the start of the app use what waits), the part on the App page, and the line on top of every page. The work is done in core/updates*.py."""
from __future__ import annotations

import logging
import re
import threading
import time

from core import self_update, updates, updates_switch, which_copy
from core.video import jobs as video_jobs

from . import model_watch

log = logging.getLogger("web")
UPDATED = re.compile(r" was updated from \S+ to \S+\.$")      # went well: that stands at the part itself, nothing to click away (his word 12-29 00:48)
EVERY, DAY = 10, 86400                                # seconds between two looks at the clock; a day. Also on a new PC nothing goes by itself in the first day
_now = {"text": "", "all": False, "own": ""}                      # all: "Install all" is not through yet; the page restarts the app only when it is
_one = threading.Lock()                               # one download at a time


def fetch(app, id_: str) -> bool:
    with _one:
        try:
            return updates.fetch(app, id_, lambda t: _now.update(text=t))
        finally:
            if not _now["all"]:
                _now["text"] = ""
            updates_switch.tidy(app)


def tick(app) -> None:
    from . import api
    key = updates_switch.watch(app)
    if key:
        api.load(app, {"body": {"quant": key}})
    box, now = updates.store(app), time.time()
    d = box.load()
    if not d["first"]:
        return box.change(lambda d: {"first": now}) and None
    if now < d["first"] + DAY:
        return
    own = self_update.store(app.base).load()          # Symphony first, the big parts after it (his word 12-29 00:49)
    if now > own["looked"] + DAY / 4 and not which_copy.workshop(app.base):
        own_look(app, own["alone"])
    if now > d["looked"] + DAY:
        updates.look(app)
        d = box.load()
    for p in [] if _now["text"] else updates.parts(app):      # he is getting something himself: not the same thing twice (12-27 21:12)
        if updates.alone(d, p) and updates.open_(d, p) and now > d["later"].get(p["id"], 0) and not (p["id"] == "ffmpeg" and video_jobs.busy()):
            fetch(app, p["id"])


def own_look(app, take: bool = False) -> None:
    """Is there a new version of the app itself? The page shows it with what is new, once (12-27 08:41: it stood there twice); take: fetched too, for the next start."""
    try:
        found = self_update.look(app.base)
        if found and take and self_update.store(app.base).load()["ready"] != found["version"]:
            self_update.fetch(app.base, found["version"])
    except (ValueError, OSError, KeyError, SyntaxError) as exc:
        self_update.store(app.base).update(looked=time.time(), said=f"Could not look for a new version: {str(exc)[:200]}")


def own_get(app, version: str) -> None:
    """In the background, so that the page can say how far it is. The page restarts the app when it is there."""
    try:
        self_update.fetch(app.base, version)
    except (ValueError, OSError, KeyError, SyntaxError) as exc:
        self_update.store(app.base).update(said=f"{version} could not be fetched: {str(exc)[:300]}")
    finally:
        _now["own"] = ""


def get_all(app) -> None:
    """Symphony first (small, and what he waits for), then the parts. One that fails does not stop the others."""
    try:
        with _one:
            own = self_update.view(app.base)
            if own["found"] and own["ready"] != own["found"]["version"]:
                _now.update(text=f"Symphony {own['found']['version']}", own=own["found"]["version"])
                try:
                    self_update.fetch(app.base, own["found"]["version"])
                except Exception as exc:
                    log.exception("fetching the app")
                    self_update.store(app.base).update(said=f"{own['found']['version']} could not be fetched: {str(exc)[:300]}")
                finally:
                    _now["own"] = ""
            for p in updates.parts(app):
                if updates.open_(updates.store(app).load(), p):
                    _now["text"] = p["name"]
                    try:
                        updates.fetch(app, p["id"], lambda t: _now.update(text=t))
                    except Exception:
                        log.exception("fetching %s", p["id"])
            updates_switch.tidy(app)
    finally:
        _now.update(text="", all=False)


def first(app) -> None:
    """What waits is used, which takes seconds; then his model is loaded as always, whatever happened."""
    from . import api, api_control
    try:
        updates_switch.at_start(app, api.ALL_CATALOG)
    except Exception:
        log.exception("updates at the start")
    api_control.autoload(app)


def loop(app) -> None:
    """The app's own thread, from its start on."""
    first(app)
    while True:
        time.sleep(EVERY)
        try:
            tick(app)
            model_watch.tick(app)
        except Exception:
            log.exception("updates")


# ---------- the page ----------
def status(app, req):
    d, rows = updates.store(app).load(), []
    for p in updates.parts(app):
        new, back = d["found"].get(p["id"]), updates_switch.can_back(app, p["id"], d)
        rows.append({"id": p["id"], "name": p["name"], "now": p["tag"], "newest": new["tag"] if new else "", "date": new["date"] if new else "", "mb": sum(f["size"] for f in new["files"]) // 1_000_000 if new else 0,
                     "newer": bool(new and updates.newer(new, p)), "open": bool(updates.open_(d, p)), "alone": updates.alone(d, p), "ready": (d["ready"].get(p["id"]) or {}).get("tag", ""),
                     "bad": d["bad"].get(p["id"], {}).get(new["tag"], "") if new else "", "error": d["error"].get(p["id"], ""), "back": back["tag"] if back else "", "done": next((n["at"] for n in reversed(d["news"]) if n.get("part") == p["id"] and UPDATED.search(n["text"]) and n["text"].endswith(f" to {p['tag']}.")), 0)})
    return {"parts": rows, "news": [n for n in d["news"] if not UPDATED.search(n["text"]) and n.get("at", 0) > time.time() - 7 * 86400][-12:], "shown": updates.shown(app), "looked": d["looked"], "text": _now["text"] or ("Next one" if _now["all"] else ""), "own": {**self_update.view(app.base), "getting": _now["own"]}}


def post(app, req):
    """{alone: {id, on}}, {check: true}, {get: id}, {back: id} or {seen: number}."""
    b, box = req["body"], updates.store(app)
    if (own := b.get("own")) is not None:             # the app itself: "look", "get", "back", or {"alone": true}
        if own == "look":
            own_look(app)
        elif own == "get":
            found = self_update.store(app.base).load()["found"]
            if not found:
                raise ValueError("There is no newer version.")
            if _now["own"]:
                raise ValueError("It is being fetched already.")
            _now["own"] = found["version"]            # beside a llama.cpp that is being fetched; that one goes on after the restart
            threading.Thread(target=own_get, args=(app, found["version"]), daemon=True).start()
        elif own == "back":
            self_update.go_back(app.base)
        elif isinstance(own, dict):
            self_update.store(app.base).update(alone=own.get("alone") is True)
        return status(app, req)
    if b.get("all") is True:                          # everything there is, one after the other; the page restarts the app once at the end
        if _now["text"]:
            raise ValueError("Another download is running. Please try again in a moment.")
        _now.update(text="Starting", all=True)
        threading.Thread(target=get_all, args=(app,), daemon=True).start()
        return status(app, req)
    if isinstance(b.get("alone"), dict):
        id_, on = updates.part(app, str(b["alone"].get("id")))["id"], b["alone"].get("on") is True
        box.change(lambda d: {"alone": {**d["alone"], id_: on}, "ready": d["ready"] if on else {k: v for k, v in d["ready"].items() if k != id_}})
    elif b.get("check") is True:
        updates.look(app)
    elif "get" in b:
        id_ = updates.part(app, str(b["get"]))["id"]
        if _now["text"]:
            raise ValueError("Another download is running. Please try again in a moment.")
        _now["text"] = "Starting"
        threading.Thread(target=fetch, args=(app, id_), daemon=True).start()
        box.change(lambda d: {"news": [{**n, "seen": n["seen"] or n.get("part") == id_} for n in d["news"]]})
    elif "back" in b:
        kept = updates_switch.go_back(app, str(b["back"]))
        return {**status(app, req), "said": f"Back to {kept['tag']}, with your settings from before. " + ("It counts at once." if b["back"] == "whisper" else "It counts from the next time a model is loaded.")}
    elif "seen" in b:
        box.change(lambda d: {"news": [{**n, "seen": n["seen"] or n["id"] == b["seen"]} for n in d["news"]]})
    return status(app, req)


ROUTES = {("GET", "/api/updates"): status, ("POST", "/api/updates"): post}
