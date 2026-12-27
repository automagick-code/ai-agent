"""Switches the ways on and off, and sends what waits in the outbox. One Desk in the app (web/api_phone.py)."""
from __future__ import annotations

import logging
import threading

from .. import awake, which_copy
from . import kept, live, outbox, way
from .line import Line

log = logging.getLogger("reach")


class Desk:
    def __init__(self, app, run, ready) -> None:
        self.app, self.run, self.ready, self.lines, self.ways = app, run, ready, {}, way.every()
        self._lock, self._pump, self._up = threading.RLock(), None, False

    def make(self, id_: str):
        base = self.app.base
        conf = {**kept.conf(base, id_), "most": int(kept.opt(base)("phone.file_mb")) * 1_000_000}
        return self.ways[id_](base, conf, lambda field: kept.secret(base, id_, field), kept.State(base, id_))

    def sync(self, again: str = "") -> None:
        """Brings what runs in line with what he has switched on. again: this way starts anew, its fields have changed."""
        with self._lock:
            want = set() if which_copy.workshop(self.app.base) else {i for i in self.ways if kept.conf(self.app.base, i).get("on") is True}      # two copies would take each other's messages
            for id_ in [i for i in self.lines if i not in want or i == again]:
                self.lines.pop(id_).close()
            for id_ in want - set(self.lines):
                w = self.make(id_)
                try:
                    missing = w.missing()
                except ValueError as exc:             # Windows does not open the kept key
                    missing = str(exc)
                line = self.lines[id_] = Line(self.app, w, self.run, self.ready)
                if missing:
                    line.state, line.bad, line.dead = missing, True, True
                else:
                    line.start()
            live["on"] = bool(self.lines)
            if self.lines and not self._pump:
                self._pump = threading.Thread(target=self._send, daemon=True, name="reach-out")
                self._pump.start()

    def _send(self, every: float = 2) -> None:
        wait = threading.Event()
        while not wait.wait(every):
            try:
                opt = kept.opt(self.app.base)
                up = bool(self.lines) and opt("phone.awake") is True
                if up != self._up:                    # the PC stays awake while a way is on, if he wants that
                    self._up = up
                    awake.begin() if up else awake.end()
                ready = {i: x.way for i, x in list(self.lines.items()) if x.connected and x.keep("user")}
                if ready:
                    outbox.pump(self.app.base, ready, opt)
            except Exception:
                log.exception("the outbox")

    def on(self, id_: str, on: bool) -> None:
        if on and which_copy.workshop(self.app.base):
            raise ValueError("The workshop copy never connects: two copies would take each other's messages. Switch it on in your own copy.")
        if on and (missing := self.make(id_).missing()):
            raise ValueError(missing)
        kept.configure(self.app.base, id_, on=on)
        self.sync()

    def view(self) -> dict:
        base, out = self.app.base, []
        for id_, cls in self.ways.items():
            conf, keep, line = kept.conf(base, id_), kept.State(base, id_), self.lines.get(id_)
            code = keep.code()
            out.append({"id": id_, "title": cls.title, "about": cls.about, "steps": list(cls.steps), "open": cls.open, "pairing": cls.pairing, "on": line is not None,
                        "state": line.state if line else "", "bad": bool(line and line.bad), "connected": bool(line and line.connected), "paired": str(keep("name") or keep("user") or "") if keep("user") else "",
                        "code": code["code"] if code else "", "ends": code["ends"] if code else 0,
                        "fields": [{**f, "secret": bool(f.get("secret")), "set": kept.there(base, id_, f["id"])} if f.get("secret") else {**f, "secret": False, "value": str(conf.get(f["id"]) or "")} for f in cls.fields]})
        return {"ways": out, "workshop": which_copy.workshop(base), "first": kept.config(base).load()["first"], "strangers": kept.state(base).load()["strangers"][:20], "waiting": outbox.waiting(base)}
