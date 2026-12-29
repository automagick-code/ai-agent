"""One way at work. One thread listens (here), one works through what came (reply.py)."""
from __future__ import annotations

import logging
import queue
import secrets
import threading
import time

from .. import guard, guard_yes, steer
from . import arrived, kept, orders, outbox
from .reply import Reply
from .way import Got, Later, Wrong

log = logging.getLogger("reach")


class Line(Reply):
    def __init__(self, app, way, run, ready) -> None:
        """run(chat, messages) -> events. ready(stopped, say): waits until a model is there, ValueError when none comes."""
        self.app, self.way, self.keep, self.run, self.ready = app, way, way.keep, run, ready
        self.end, self.halted, self.queue, self.asks, self.old = threading.Event(), threading.Event(), queue.Queue(), {}, []
        self.state, self.bad, self.connected = "Connecting", False, False
        self.what, self.doing, self.since, self.chat, self.dead, self.so_far, way.line = "", "", 0.0, "", False, "", self
        self.threads = [threading.Thread(target=f, daemon=True, name=f"reach-{way.id}") for f in (self._listen, self._work)]

    def opt(self):
        return kept.opt(self.app.base, self.way.id)

    def start(self) -> None:
        for t in self.threads:
            t.start()

    def close(self) -> None:
        self.end.set()
        self.halt()
        self.queue.put(None)

    # ---------- the line itself ----------
    def _said(self, text: str) -> None:
        self.connected, self.bad, self.state = True, False, text or self.state

    def _listen(self) -> None:
        pause, first = 2.0, time.monotonic()
        while not self.end.is_set():
            began = time.monotonic()
            try:
                self.way.listen(self.end, self.got, self._said)
                continue
            except Wrong as exc:
                self.connected, self.bad, self.state, self.dead = False, True, str(exc), True
                return                                # only he can mend it: a new token or password starts it again
            except Later as exc:
                self.bad, self.state, wait = True, str(exc), exc.seconds
                if time.monotonic() - first < 45:     # just switched on: the last question of the one before it may still be open
                    self.bad, self.state, wait = False, "Connecting", 5
            except Exception as exc:                  # no internet, the PC slept, an odd answer: never the end
                if not isinstance(exc, OSError):
                    log.exception("way %s", self.way.id)
                pause = 2.0 if time.monotonic() - began > 60 else min(pause * 2, self.way.AGAIN)
                self.bad, self.state, wait = True, f"{str(exc)[:300] or type(exc).__name__} (it is tried again by itself).", pause
            self.connected = False
            self.end.wait(wait)

    def tell(self, text: str) -> None:
        """An answer for him. The internet is gone: it waits in the outbox."""
        try:
            self.way.say(text)
        except (OSError, Later, Wrong) as exc:
            log.info("%s: %s", self.way.id, exc)
            outbox.put(self.app.base, text, to=self.way.id, now=True)

    def ask(self, text: str, do) -> str:
        """A question with yes and no. do(True or False) is called once."""
        number = secrets.token_hex(8)
        self.asks[number] = {"do": do, "at": time.time()}
        try:
            self.way.say(text, number)
        except (OSError, Later, Wrong) as exc:
            log.info("%s: a question did not reach him: %s", self.way.id, exc)
            self.asks.pop(number, None)
            return ""
        return number

    # ---------- what came in ----------
    def got(self, m: Got) -> None:
        """Called by the listening thread, only with what is surely from him."""
        try:
            self._got(m)
        except Exception as exc:                      # one odd message never stops the line
            log.exception("a message from %s", self.way.id)
            self.tell(f"That did not work: {str(exc)[:200] or type(exc).__name__}")

    def _answer(self, number: str, yes: bool) -> None:
        if one := self.asks.pop(number, None):
            one["do"](yes)
        else:
            self.tell("That question is not waiting any more, so your answer changed nothing.")

    def _got(self, m: Got) -> None:
        for note in m.notes:
            self.tell(note)
        if m.answer:
            return self._answer(*m.answer)
        if m.at and time.time() - m.at > float(self.opt()("phone.late")) * 60:
            self.old.append(m)
            return self.queue.put("old")
        self.take(m)

    def take(self, m: Got) -> None:
        if m.voice:
            try:
                m.text = f"{m.text}\n{arrived.hear(self.app.base, m.voice, self.opt())}".strip()
                self.tell(f"I heard: {m.text}")
            except ValueError as exc:
                self.tell(str(exc))
            m.voice = b""
        text = m.text.strip()
        if text.startswith("/") and not text.startswith("//"):
            return self.tell(orders.do(self, text))
        word = text.lower().strip(" .!")
        if len(self.asks) == 1 and (word in ("no", "nope", "nein") or guard_yes.is_yes(text)) and not m.files:
            return self._answer(next(iter(self.asks)), guard_yes.is_yes(text))
        if not (text or m.files or m.outside):
            return
        if self.chat and steer.busy(self.chat):       # it works: he adds something
            added = text + arrived.put(self.app, self.chat, m)
            if steer.add(self.chat, added):
                guard.adds(self.chat, added)
                return self.tell("I take that along.")
        self.queue.put(m)

    def add(self, text: str) -> None:
        self.queue.put(Got(text=text, at=time.time()))

    def halt(self) -> str:
        """/stop: the work and what waits in line."""
        n = 0
        while not self.queue.empty():
            try:
                n += self.queue.get_nowait() is not None
            except queue.Empty:
                break
        busy = bool(self.what)
        if busy:
            self.halted.set()
        self.asks.clear()
        return ("Stopped." if busy else "Nothing was running.") + (f" {n} waiting message{'s' if n > 1 else ''} dropped." if n else "")
