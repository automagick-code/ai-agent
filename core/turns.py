"""TAKING TURNS (his go, 12-25 21:54): there is one model, so one chat works and the others wait in line. While a chat waits for his Allow, or stands at a red step, the next one has the model."""
from __future__ import annotations

import threading

from . import approvals, awake, steer

_line: list = []                                      # [chat, name]; the first one works
_cond = threading.Condition()


def line() -> list[str]:
    with _cond:
        return [t[0] for t in _line]


def _wait(ticket: list):
    """Until it is the first. Says every second what it waits for, so that a closed page is noticed."""
    with _cond:
        if ticket not in _line:
            _line.append(ticket)
    while True:
        with _cond:
            at = next(n for n, t in enumerate(_line) if t is ticket)
            if at == 0:
                return
            first = _line[0][1]
            _cond.wait(1)
        yield {"type": "status", "text": f"Waiting for its turn, {at} before it. The model works at: {first}"}


def _leave(ticket: list) -> None:
    with _cond:
        _line[:] = [t for t in _line if t is not ticket]
        _cond.notify_all()


def take(chat: str, name: str, work):
    """Generator around the events of one reply. work() makes them; it is called when it is this chat's turn."""
    ticket, box = [chat, " ".join(str(name).split())[:60] or "a chat"], steer.open_for(chat) if chat else None
    awake.begin()
    try:
        yield from _wait(ticket)
        away, inner = False, work()
        try:
            for ev in inner:
                if away and ev.get("type") not in ("ping", "status"):      # he has answered: in line again
                    away = False
                    yield from _wait(ticket)
                if ev.get("type") == "approve":
                    away = True
                    approvals.belongs(str(ev.get("id")), chat)
                    _leave(ticket)
                yield ev
        finally:
            getattr(inner, "close", lambda: None)()
    finally:
        awake.end()
        _leave(ticket)
        if box:
            steer.close(chat, box)
