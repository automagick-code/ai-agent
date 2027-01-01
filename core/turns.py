"""TAKING TURNS (his go, 12-25 21:54): there is one model, so one chat works and the others wait in line. While a chat waits for his Allow, or stands at a red step, the next one has the model. The same while it waits until he leaves mouse and keyboard alone (12-31: such a job had held the line for half an hour, and nobody saw it).
working(): every reply that is under way, for the chat list, the small bar and the question before a restart. stop(): ends one from outside, also a timed job that has no chat in the list."""
from __future__ import annotations

import threading
import time

from . import approvals, awake, steer

PC = "Waiting: you are using the PC"                   # how the status of a step with mouse and keyboard begins while it waits for him (hands.py)
_line: list = []                                      # [chat, name]; the first one works
_all: list[dict] = []                                 # every reply that is under way, also those that left the line for a while
_cond = threading.Condition()


def line() -> list[str]:
    with _cond:
        return [t[0] for t in _line]


def working() -> list[dict]:
    """[{chat, name, since, doing, state}], the oldest first. state: works, turn (waits for the model), you (waits for his answer), pc (waits until he leaves the PC alone)."""
    with _cond:
        return [{k: r[k] for k in ("chat", "name", "since", "doing", "state")} for r in _all]


def stop(chat: str) -> bool:
    """It ends at its next sign of life, within a second or two. False = nothing runs there."""
    with _cond:
        rows = [r for r in _all if r["chat"] == chat]
        for r in rows:
            r["stop"] = True
        _cond.notify_all()
    return bool(rows)


def _wait(ticket: list, row: dict):
    """Until it is the first. Says every second what it waits for, so that a closed page is noticed."""
    with _cond:
        if ticket not in _line:
            _line.append(ticket)
    while not row["stop"]:
        with _cond:
            at = next(n for n, t in enumerate(_line) if t is ticket)
            if at == 0:
                row["state"] = "works"
                return
            first = _line[0][1]
            row.update(state="turn", doing=f"Waiting for its turn, {at} before it")
            _cond.wait(1)
        yield {"type": "status", "text": f"Waiting for its turn, {at} before it. The model works at: {first}"}


def _leave(ticket: list) -> None:
    with _cond:
        _line[:] = [t for t in _line if t is not ticket]
        _cond.notify_all()


def take(chat: str, name: str, work):
    """Generator around the events of one reply. work() makes them; it is called when it is this chat's turn."""
    ticket, box = [chat, " ".join(str(name).split())[:60] or "a chat"], steer.open_for(chat) if chat else None
    row = {"chat": chat, "name": ticket[1], "since": time.time(), "doing": "", "state": "turn", "stop": False}
    awake.begin()
    with _cond:
        _all.append(row)
    try:
        yield from _wait(ticket, row)
        away, inner = "", iter(()) if row["stop"] else work()
        try:
            for ev in inner:
                kind = ev.get("type")
                if kind == "status":
                    row["doing"] = str(ev.get("text") or "")[:160]
                    if not away and row["doing"].startswith(PC):      # the step needs his mouse: the model is free meanwhile
                        away, row["state"] = "pc", "pc"
                        _leave(ticket)
                elif away and kind != "ping":                        # he has answered, or the step is done: in line again
                    away = ""
                    yield from _wait(ticket, row)
                if row["stop"]:
                    break
                if kind == "approve":
                    away, row["state"], row["doing"] = "you", "you", "Waiting for your answer"
                    approvals.belongs(str(ev.get("id")), chat)
                    _leave(ticket)
                yield ev
        finally:
            getattr(inner, "close", lambda: None)()
        if row["stop"]:
            yield {"type": "error", "message": "You stopped it."}
    finally:
        awake.end()
        _leave(ticket)
        with _cond:
            _all[:] = [r for r in _all if r is not row]
        if box:
            steer.close(chat, box)
