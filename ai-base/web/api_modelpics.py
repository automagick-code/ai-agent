"""Reading the pictures of a model's page with a model that can see. When the loaded one cannot, another one is loaded for it, only after the
user's click, and the old one comes back afterwards, whatever happens in between."""
from __future__ import annotations

import base64
import logging
import re
import threading
import time
from pathlib import Path

from core import pagepics

log = logging.getLogger("web")


class Job:
    def __init__(self) -> None:
        self.running = self.stop = False
        self.text = self.error = self.key = ""
        self.done = self.total = 0
        self.read: list[dict] = []                   # one entry per picture that was looked at
        self.thread: threading.Thread | None = None


def job(app) -> Job:
    got = getattr(app, "page_pics", None)
    if got is None:
        got = app.page_pics = Job()
    return got


def refuse_while_busy(app) -> None:
    j = job(app)
    if j.running and threading.current_thread() is not j.thread:
        raise ValueError("The pictures of a model's page are being read. Wait until that is done, or stop it there.")


def offer(app) -> dict:
    """Who can read the pictures: {"now": name of the loaded model or "", "others": [...], "loaded": what is loaded}."""
    status = app.server.status()
    ready = status["state"] == "ready"
    sees = ready and pagepics.can_see(status["port"])
    return {"now": status["label"] if sees else "", "loaded": status["label"] if ready else "", "others": [] if sees else pagepics.readers(app.get_scan().get("models", []))}


def _ready(app, key: str, j: Job | None = None, seconds: float = 400) -> int:
    end = time.monotonic() + seconds
    while time.monotonic() < end and not (j and j.stop):
        status = app.server.status()
        if status["state"] == "ready" and status["key"] == key:
            return status["port"]
        if status["state"] in ("error", "idle"):
            raise ValueError(f"The model did not load: {status['message']}")
        time.sleep(0.2)
    raise ValueError("Stopped." if j and j.stop else "The model took too long to load.")


def _load(app, key: str, sees: bool) -> None:
    from web import api
    api.load(app, {"body": {"quant": key, "use_mmproj": sees}})


def _work(app, j: Job, book, reader: str, specs: dict) -> None:
    before, saw, swapped = app.server.status(), True, False
    try:
        if reader:
            saw = before["state"] != "ready" or pagepics.can_see(before["port"]) or "--mmproj" in _command(app)
            j.text = "Loading the model that can see"
            swapped = True
            _load(app, reader, True)
            port = _ready(app, reader, j)
            if not pagepics.can_see(port):
                raise ValueError("That model loaded, but llama-server says it cannot take pictures.")
        else:
            port = before["port"]
        for p in book.pictures:
            if j.stop:
                raise ValueError("Stopped.")
            j.text = f"Reading picture {j.done + 1} of {j.total}"
            entry = {"name": p["name"], "problem": "", "title": "", "text": "", "found": 0}
            try:
                got = pagepics.read(port, p, specs)
                new = book.add([{k: v for k, v in c.items() if k != "row"} for c in got["sets"]], p["page"], p["label"], p["url"], {"picture": p["name"]})
                entry.update(problem=got["problem"], title=got["title"], text=got["text"], found=len(new))
            except ValueError as exc:
                entry["problem"] = str(exc)
            j.read.append(entry)
            j.done += 1
    except Exception as exc:
        if not isinstance(exc, (ValueError, OSError)):
            log.exception("reading the pictures of a page")
        j.error = str(exc)
    finally:
        if swapped:
            try:
                if before["state"] in ("ready", "starting") and before["key"]:
                    _load(app, before["key"], saw)
                    j.text = f"{before['label']} is being loaded again"
                else:
                    app.server.stop()
                    j.text = "The model that read the pictures is unloaded again"
            except Exception as exc:
                j.error = (j.error + " " if j.error else "") + f"The model from before could not be loaded again: {exc}"
        j.running = False


def _command(app) -> str:
    try:
        with open(app.server.log_path, encoding="utf-8", errors="replace") as f:
            return f.readline()
    except OSError:
        return ""


def start(app, req):
    """body: quant, url (as in /api/modelpage), reader = the quant to load for it, or "" for the loaded model."""
    from web import api_bench, api_modelpage, api_speed
    b = req["body"]
    refuse_while_busy(app)
    api_speed.refuse_while_busy(app)
    if api_bench._state["running"]:
        raise ValueError("The bench is running and needs the loaded model.")
    book = api_modelpage.kept(app, str(b.get("quant", "")), str(b.get("url", "")))
    if not book or not book.pictures:
        raise ValueError("Read the page first.")
    reader, who = str(b.get("reader", "")), offer(app)
    if reader and reader not in {o["key"] for o in who["others"]}:
        raise ValueError("That model cannot read pictures.")
    if not reader and not who["now"]:
        raise ValueError("The loaded model cannot see pictures.")
    book.configs = [c for c in book.configs if not c.get("picture")]
    j = app.page_pics = Job()
    j.running, j.total, j.key = True, len(book.pictures), str(b.get("quant", ""))
    j.thread = threading.Thread(target=_work, args=(app, j, book, reader, api_modelpage.specs(app)), daemon=True)
    j.thread.start()
    return status(app, req)


def status(app, req):
    j = job(app)
    return {"running": j.running, "text": j.text, "error": j.error, "done": j.done, "total": j.total, "read": j.read}


def stop(app, req):
    job(app).stop = True
    return status(app, req)


def picture(app, req):
    """One crop, by the name the page reading gave it."""
    name = str(req["query"].get("name", ""))
    if not re.fullmatch(r"[0-9a-f]{12}/\d{1,3}\.png", name):
        raise ValueError("No such picture.")
    return {"data": base64.b64encode((Path(app.base) / "cache" / "page-pictures" / name).read_bytes()).decode()}


ROUTES = {("POST", "/api/modelpage/pictures"): start, ("GET", "/api/modelpage/pictures"): status, ("POST", "/api/modelpage/pictures/stop"): stop,
          ("GET", "/api/modelpage/picture"): picture}
