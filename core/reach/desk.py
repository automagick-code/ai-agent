"""Switches the ways on and off, and sends what waits in the outbox. One Desk in the app (web/api_phone.py)."""
from __future__ import annotations

import logging
import threading

from .. import awake, flows, which_copy
from . import kept, live, outbox, own, way
from .line import Line

log = logging.getLogger("reach")


class Desk:
    def __init__(self, app, run, ready, flow=None) -> None:
        """flow(chat, message) -> text: a small job of the model by itself, for connections made of job flows (way_flow.py)."""
        self.app, self.run, self.ready, self.flow, self.lines = app, run, ready, flow, {}
        self._lock, self._pump, self._up = threading.RLock(), None, False

    @property
    def ways(self) -> dict:
        return own.every(self.app.base)

    def make(self, id_: str):
        base = self.app.base
        conf = {**kept.conf(base, id_), "most": int(kept.opt(base, id_)("phone.file_mb")) * 1_000_000}
        cls = self.ways[id_]
        w = cls(base, conf, lambda field: kept.secret(base, id_, field), kept.State(base, id_))
        w.work = self.flow
        w.id, w.title = id_, own.name(base, id_, cls)      # there can be two of a kind
        return w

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
                up = any(kept.opt(self.app.base, i)("phone.awake") is True for i in list(self.lines))
                if up != self._up:                    # the PC stays awake while a way is on, if he wants that
                    self._up = up
                    awake.begin() if up else awake.end()
                ready = {i: x.way for i, x in list(self.lines.items()) if x.connected and x.keep("user")}
                if ready:
                    outbox.pump(self.app.base, ready)
            except Exception:
                log.exception("the outbox")

    def on(self, id_: str, on: bool) -> None:
        if on and which_copy.workshop(self.app.base):
            raise ValueError("The workshop copy never connects: two copies would take each other's messages. Switch it on in your own copy.")
        if on and (missing := self.make(id_).missing()):
            raise ValueError(missing)
        kept.configure(self.app.base, id_, on=on)
        self.sync()

    def remove(self, id_: str) -> None:
        with self._lock:
            cls = self.ways[id_]
            if line := self.lines.pop(id_, None):
                line.close()
            own.remove(self.app.base, id_, cls)
        self.sync()

    def view(self) -> dict:
        base, out = self.app.base, []
        for id_, cls in own.listed(base, self.ways).items():
            conf, keep, line = kept.conf(base, id_), kept.State(base, id_), self.lines.get(id_)
            code = keep.code()
            out.append({**(line.way if line else self.make(id_)).shown(), "id": id_, "kind": cls.id, "title": own.name(base, id_, cls), "about": cls.about, "steps": list(cls.steps), "open": cls.open, "pairing": cls.pairing, "on": line is not None,
                        "state": line.state if line else "", "bad": bool(line and line.bad), "connected": bool(line and line.connected), "paired": str(keep("name") or keep("user") or "") if keep("user") else "",
                        "code": code["code"] if code else "", "ends": code["ends"] if code else 0,
                        "fields": [{**f, "secret": bool(f.get("secret")), "set": kept.there(base, id_, f["id"])} if f.get("secret") else {**f, "secret": False, "value": str(conf.get(f["id"]) or "")} for f in cls.fields], **own.view(base, id_, cls.id)})
        return {"ways": out, "workshop": which_copy.workshop(base), "first": outbox.usual(base), "note": kept.config(base).load()["note"] is True, "kinds": [{"id": k, "title": c.title, "about": c.about} for k, c in way.every().items()],
                "starts": [{"id": k, "title": t, "help": x} for k, (t, x, _v) in own.START.items()], "strangers": kept.state(base).load()["strangers"][:20], "waiting": outbox.waiting(base), "flows": [f["name"] for f in flows.listing(base) if f["own"]]}
