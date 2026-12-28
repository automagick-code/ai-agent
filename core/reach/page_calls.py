"""What a paired phone can ask the phone page for. This list is all there is: none of the app's own calls answers here. Whatever he writes goes the way of a message from Telegram (line.py, reply.py), so the page Permissions and may.py count the same."""
from __future__ import annotations

import json
import secrets
import time
from datetime import date

from .. import appdb, day, flows, steer, timers
from . import page_feed, talk
from .page_sign import No
from .way import Got

HELD, TEXT = 25, 20_000                               # seconds a question for news is held; letters of one message


def _live(way) -> dict:
    """What it does now. Changes all the time, so it is not kept."""
    line = way.line
    return {"working": bool(line.what), "what": line.what, "doing": line.doing, "text": line.so_far[-6000:], "queue": line.queue.qsize(), "asks": list(line.asks), "since": line.since if line.what else 0}


def _view(way, rows: list, now: dict | None = None) -> dict:
    here, now = way.here(), now or _live(way)
    return {"chat": here, "title": next((c["title"] for c in way.feed.chats(here) if c["id"] == here), "New chat"), "rows": [{k: v for k, v in r.items() if k != "chat"} for r in rows], "live": now, "stamp": _stamp(now)}


def _stamp(now: dict) -> str:
    return f"{hash(json.dumps(now, sort_keys=True)) & 0xffffffff:x}"


def news(way, q, body, phone):
    """Held until something is new, 25 seconds at most: so an answer is there at once, and the phone does not ask without end."""
    try:
        after = int(q.get("after") or 0)
    except ValueError:
        raise No(400, "after is a number.") from None
    if (n := way.polls.get(phone, 0)) >= 3:
        raise No(429, "Too many open pages.")
    way.polls[phone] = n + 1
    end, stopped = time.monotonic() + HELD, way.closed
    try:
        while True:
            now, here, last = _live(way), way.here(), way.feed.last()
            rows = way.feed.rows(here, after)
            if rows or _stamp(now) != q.get("stamp") or here != q.get("chat", "") or time.monotonic() > end or stopped.is_set():
                return {**_view(way, rows, now), "last": last}
            with way.feed.news:
                way.feed.news.wait(.5)
    finally:
        way.polls[phone] = max(0, way.polls.get(phone, 1) - 1)


def chat(way, q, body, phone):
    last = way.feed.last()                            # before the rows: what comes in between is sent once more, never lost
    return {**_view(way, way.feed.chat(way.here())), "last": last}


def chats(way, q, body, phone):
    return {"chats": way.feed.chats(way.here())[:60], "now": way.here()}


def _free(way) -> None:
    if way.line.what or way.line.queue.qsize():
        raise No(409, "It is still working in the other chat. Wait for it, or press Stop first.")


def open_(way, q, body, phone):
    with way.lock:
        _free(way)
        if steer.busy(str(body.get("chat"))):
            raise No(409, "The PC is just working in that chat.")
        page_feed.open_chat(way.keep, way.feed, str(body.get("chat") or ""))
    return chat(way, q, body, phone)


def new(way, q, body, phone):
    with way.lock:
        _free(way)
        talk.new(way.keep)
    return chat(way, q, body, phone)


def picture(way, q, body: bytes, phone):
    """First the picture, then the message that names it."""
    name = str(q.get("name") or "photo.jpg")[-100:]
    with way.lock:
        now = time.monotonic()
        way.brought = {k: v for k, v in way.brought.items() if now - v[0] < 900}
        if len(way.brought) >= 6:
            raise No(429, "Send these pictures first.")
        id_ = secrets.token_hex(8)
        way.brought[id_] = (now, phone, name, body)
    return {"id": id_}


def say(way, q, body, phone):
    text, wanted = str(body.get("text") or "").strip(), body.get("files") or []
    if len(text) > TEXT:
        raise No(413, "That is too long for one message.")
    mark = (phone, str(body.get("mark") or "")[:80])
    with way.lock:                                    # one after the other, in the order they came
        if mark[1] and mark in way.marks:             # the answer to the first time got lost on the way
            return {"ok": True}
        files = [way.brought.pop(str(f))[2:] for f in wanted[:6] if way.brought.get(str(f), (0, ""))[1] == phone]
        if len(files) != len(wanted):
            raise No(410, "A picture did not arrive. Take it once more.")
        if not text and not files:
            raise No(400, "Nothing to send.")
        way.feed.put("me", text, way.here(), **({"files": [f[0] for f in files]} if files else {}))
        way.marks = [*way.marks, mark][-200:]
        way.got(Got(text=text, at=time.time(), files=[(n, d) for n, d in files]))
    return {"ok": True}


def answer(way, q, body, phone):
    number, yes = str(body.get("number") or ""), body.get("yes") is True
    if number not in way.line.asks:
        raise No(410, "That question is not waiting any more, so your answer changed nothing.")
    way.feed.answered(number, yes)
    way.got(Got(at=time.time(), answer=(number, yes)))
    return {"ok": True}


def stop(way, q, body, phone):
    said = way.line.halt()
    way.feed.ring()
    return {"said": said}


def jobs(way, q, body, phone):
    appdb.open_db(way.base)
    return {"timed": [{"id": e["id"], "what": e["what"][:200], "says": timers.says(e), "next": e["next"], "on": e.get("on", True)} for e in timers.rows(way.base)],
            "flows": [{"name": f["name"], "about": next((x.strip("# ") for x in f["text"].splitlines() if x.strip("# ")), "")[:140]} for f in flows.listing(way.base)]}


def job(way, q, body, phone):
    """Start one. A timed job runs as it always does; a job flow is a message of his in this chat."""
    if body.get("timed") is not None:
        e = timers.change(way.base, body["timed"], now_=True, phone=True)
        return {"said": f"Started: {e['what'][:120]}. Its result is sent to your phone."}
    name = next((f["name"] for f in flows.listing(way.base) if f["name"] == body.get("flow")), None)
    if not name:
        raise No(404, "There is no such job flow any more.")
    return say(way, q, {"text": f"Do the job flow {name}."}, phone) and {"said": ""}


def today(way, q, body, phone):
    return {"text": day.text(day.of(way.base, date.today().isoformat())) or "Nothing until now."}


def leave(way, q, body, phone):
    """This phone forgets the PC, and the PC forgets it."""
    way.guard.drop(phone)
    return {"ok": True}


def file(way, q, body, phone):
    data = way.feed.fetch(str(q.get("id") or ""))
    if data is None:
        raise No(404, "That file is not kept any more.")
    return data


CALLS = {("GET", "/news"): news, ("GET", "/chat"): chat, ("GET", "/chats"): chats, ("GET", "/jobs"): jobs, ("GET", "/today"): today, ("GET", "/file"): file,
         ("POST", "/say"): say, ("POST", "/answer"): answer, ("POST", "/stop"): stop, ("POST", "/open"): open_, ("POST", "/new"): new, ("POST", "/job"): job, ("POST", "/picture"): picture, ("POST", "/leave"): leave}


def most(way, path: str) -> int:
    """How big what is sent may be."""
    return int(way.conf.get("most") or 20_000_000) if path == "/picture" else 100_000
