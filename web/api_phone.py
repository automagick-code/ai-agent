"""Page Jobs, "Phone": messages from outside (core/reach). This file joins them with the chat: the same api_agent.run as for a message in the page."""
from __future__ import annotations

import logging
import time

from core.reach import desk, kept, may

_desk: list = []


def run(app):
    def work(chat: str, messages: list):
        from . import api_agent, api_chat
        try:
            port = api_chat.ensure_proxy(app)
        except Exception:                             # its fixed address is taken: then straight to the model
            port = app.server.status().get("port")
        return api_agent.run(app, port, messages, None, chat)
    return work


def ready(app):
    def wait(stopped, say, most: float = 900) -> None:
        """Until a model can be asked. He is told once when that takes a while."""
        from . import api_bench, api_control
        fine = lambda: app.server.status().get("state") == "ready" and not api_bench._state["running"]      # noqa: E731
        if fine():
            return
        if getattr(app, "resting", False):
            api_control.wake(app)
        elif app.server.status().get("state") in ("idle", "error"):
            api_control.autoload(app)
        if app.server.status().get("state") in ("idle", "error"):
            raise ValueError("no model is loaded on the PC, and none has a star, so I do not know which to load. Give one a star on the page Model library, then I load it by myself.")
        say("One moment, the model is being loaded." if not api_bench._state["running"] else "The model is being tested right now. I begin as soon as it is free.")
        end = time.monotonic() + most
        while time.monotonic() < end and not stopped():
            if fine():
                return
            time.sleep(.5)
        if not stopped():
            raise ValueError("no model was free for a quarter of an hour.")
    return wait


def of(app) -> desk.Desk:
    if not _desk or _desk[0].app is not app:
        _desk[:] = [desk.Desk(app, run(app), ready(app))]
    return _desk[0]


def start(app) -> None:
    try:
        of(app).sync()
    except Exception:                                 # the app starts in any case
        logging.getLogger("reach").exception("the ways to his phone")


def get(app, req):
    return {**of(app).view(), "never": [{"label": a, "help": b} for a, b in may.NEVER.values()]}


def post(app, req):
    """{way, set: {field: text}}, {way, forget: field}, {way, on}, {way, pair: true}, {way, unpair: true}, {way, test: true}, {first: way}, {strangers: "forget"}."""
    b, d = req["body"], of(app)
    if b.get("strangers") == "forget":
        kept.state(app.base).update(strangers=[])
    if "first" in b:
        kept.config(app.base).update(first=b["first"] if b["first"] in d.ways else "")
    id_ = str(b.get("way") or "")
    if not id_:
        return get(app, req)
    if id_ not in d.ways:
        raise ValueError("There is no such way.")
    keep, fields = kept.State(app.base, id_), {f["id"]: f for f in d.ways[id_].fields}
    if isinstance(b.get("set"), dict):
        for name, text in b["set"].items():
            if name not in fields:
                raise ValueError("There is no such box.")
            if fields[name].get("secret"):
                kept.put_secret(app.base, id_, name, text)
            else:
                kept.configure(app.base, id_, **{name: str(text or "").strip()[:200]})
        if {"token", "mine", "address"} & set(b["set"]):      # another bot or mailbox: who was trusted there is not trusted here
            keep.put(user=None, name="", code=None, offset=0, valid=None, last=0, server="")
        d.sync(again=id_)
    if "on" in b:
        d.on(id_, b["on"] is True)
    if b.get("pair") is True:
        if id_ not in d.lines or d.lines[id_].dead:
            raise ValueError("Switch it on first, so that it can hear the code.")
        keep.new_code()
        d.lines[id_].way.look()
    if b.get("unpair") is True:
        keep.put(user=None, name="", code=None)
        if id_ in d.lines:
            d.lines[id_].halt()
    if b.get("test") is True:
        if id_ not in d.lines or not keep("user"):
            raise ValueError("Switch it on and pair your phone first.")
        try:
            d.lines[id_].way.say("This is a test from Symphony. It works. Write /help to see what you can do here.")
        except Exception as exc:
            raise ValueError(f"The test did not go out: {exc}") from None
    return get(app, req)


ROUTES = {("GET", "/api/phone"): get, ("POST", "/api/phone"): post}
