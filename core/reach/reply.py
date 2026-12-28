"""The work for a message from his phone: the same path as a message in the page (run = web/api_agent.run), so every permission counts as always, and may.py comes on top. The half of line.Line that runs in the second thread."""
from __future__ import annotations

import logging
import time

from .. import approvals, timers
from . import arrived, live, may, outbox, talk
from .way import Got, Later, Wrong

log = logging.getLogger("reach")
STOPPED = "Stopped by you."
STAYS = 600                                           # seconds the model stays loaded after the last answer when the window is closed


class Reply:
    def _work(self) -> None:
        while not self.end.is_set():
            m = self.queue.get()
            if m is None or self.end.is_set():
                continue
            live["work"] += 1
            try:
                self._late() if m == "old" else self._one(m)
            except Exception as exc:
                log.log(logging.INFO if isinstance(exc, ValueError) else logging.ERROR, "a job from %s: %s", self.way.id, exc, exc_info=not isinstance(exc, ValueError))
                self.tell(f"It did not work: {str(exc)[:300] or type(exc).__name__}")
            finally:
                live["work"] -= 1
                live["until"] = time.monotonic() + STAYS
                self.what = self.doing = self.chat = self.so_far = ""

    def _late(self) -> None:
        """What he wrote while the PC was off or asleep: never done without a word about it."""
        time.sleep(.3)                                # the others of the same morning come in a moment
        rows, self.old = self.old, []
        if not rows:
            return
        listed = "\n".join(f"- {time.strftime('%a %H:%M', time.localtime(r.at))}: {(r.text or 'a file or voice message')[:200]}" for r in rows)
        rows, how = [r for r in rows if not r.text.startswith("/")], self.opt()("phone.old")
        if how == "do" and rows:
            self.tell(f"The PC was not reachable when you wrote this. I do it now:\n{listed}")
            return [self.take(r) for r in rows] and None
        if how == "say" or not rows:
            return self.tell(f"The PC was not reachable when you wrote this, so I did nothing. Write it again if it still counts:\n{listed}")
        if not self.ask(f"The PC was not reachable when you wrote this:\n{listed}\n\nShall I do it now?", lambda yes: [self.take(r) for r in rows] if yes else self.tell("Good, I leave it.")):
            self.tell(f"The PC was not reachable when you wrote this, so I did nothing:\n{listed}")

    def _one(self, m: Got) -> None:
        base, self.since = self.app.base, time.time()
        self.what = " ".join((m.text or "what you sent").split())[:80]
        self.halted.clear()
        self.ready(self.halted.is_set, self.tell)
        if self.halted.is_set():
            return
        chat = self.chat = talk.chat(self.keep)
        text = (m.text or "(He sent this without a word about it. Say in one or two sentences what it is, and ask him what he wants done with it.)") + arrived.put(self.app, chat, m)
        with may.from_outside(chat):
            said = self._reply(chat, [*talk.before(base, chat, self.keep), {"role": "user", "content": text}])
        if self.keep("chat") == chat:                 # not after /new
            talk.add(self.keep, text, said)
        timers.bring(base, chat, said, said=text, title=talk.title(self.keep, self.way))
        if said != STOPPED:                           # /stop was answered already
            self.tell(said)

    def _reply(self, chat: str, messages: list) -> str:
        opt, text, held, waited = self.opt(), "", [], False
        shown = last = time.monotonic()
        open_ = ""                                    # the question he has on his phone now
        events = self.run(chat, messages)
        try:
            for ev in events:
                kind, now = ev.get("type"), time.monotonic()
                if self.halted.is_set():
                    return f"{text.strip()}\n\n{STOPPED}".strip()
                if open_ and kind not in ("ping", "status"):
                    if self.asks.pop(open_, None):
                        self.tell("I waited for your answer long enough and go on without it. It is on your list at the PC where that is possible.")
                    open_ = ""
                if kind == "approve":
                    open_ = self._question(ev, opt, held)
                elif kind == "tool":
                    text, self.so_far, self.doing = "", "", f"Last step: {ev.get('name')} {str(ev.get('detail') or '')[:100]}".strip()
                elif kind == "content":
                    self.so_far = text = text + ev.get("text", "")
                elif kind == "error":
                    raise ValueError(ev.get("message") or "the model stopped")
                elif kind == "status" and str(ev.get("text")).startswith("Waiting for its turn") and not waited:
                    waited = True
                    self.tell("The model is busy with something else. Yours comes right after.")
                if now - shown > 5 and not self.asks:
                    shown = now
                    self._sign()
                every = float(opt("phone.progress")) * 60
                if every and not self.way.LIVE and now - last > every and not self.asks and not outbox.quiet(opt):
                    last = now
                    self.tell(f"Still at it. {self.doing}".strip())
        finally:
            getattr(events, "close", lambda: None)()
        return (text.strip() or "It ended without a result.") + ("\n\nThis waits for your yes at the PC, so it was not done: " + "; ".join(held) if held else "")

    def _sign(self) -> None:
        try:
            self.way.busy()
        except (OSError, Later, Wrong):
            pass

    def _question(self, ev: dict, opt, held: list) -> str:
        """Yes and no on the phone, or a no at once when this kind is not for the phone."""
        what, key = str(ev.get("summary") or ev.get("title") or "something"), str(ev.get("id"))

        def answer(yes: bool) -> None:
            try:
                approvals.answer(key, yes)
            except ValueError:
                self.tell("That question is not waiting any more, so your answer changed nothing.")
        detail = str(ev.get("detail") or "")
        shown = f"{what}\n\n{detail[:1500]}" + ("\n(It goes on; the whole of it stands at the PC.)" if len(detail) > 1500 else "")
        number = self.ask(shown.strip(), answer) if may.event(ev, opt) else ""
        if not number:
            held.append(what[:200])
            answer(False)
        return number
