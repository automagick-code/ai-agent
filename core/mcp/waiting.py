"""CALLS OF MCP TOOLS THAT TAKE LONG (his word 01-01 13:25: like long commands). After two quiet minutes nothing is stopped: the model is told and decides, with the tool "program": op wait, look or stop. The answer comes from there when it is ready.
Only where nobody set a time limit: one he set at a server or a tool still ends the call."""
from __future__ import annotations

import time

from ..shell import Said
from . import wire

FIRST, KEEP, LONGEST = 901, 4 * 3600, 3600            # their numbers, apart from those of programs; so long one is kept; one wait at most (seconds)
_calls: dict[int, dict] = {}


def _said(text: str, running: bool = False) -> Said:
    out = Said(text)
    out.state = "running" if running else ""
    return out


def _tidy() -> None:
    for number, c in list(_calls.items()):
        if time.monotonic() - c["began"] > KEEP:
            _drop(number, "nobody asked for it for hours")


def _drop(number: int, why: str) -> None:
    c = _calls.pop(number, None)
    if c and not c["slot"].done.is_set():
        c["wire"].forget(c["slot"], why)


def _stands(c: dict) -> str:
    quiet = time.monotonic() - c["slot"].heard
    return f"It runs for {time.monotonic() - c['began']:.0f} seconds. " + (f"The last it reported, {quiet:.0f} seconds ago: {c['slot'].progress}." if c["slot"].progress else "It reported no progress.")


def keep(name: str, quiet: wire.Quiet, done) -> Said:
    """done(found): makes the text for the model out of the answer, as if it had come at once."""
    _tidy()
    number = max(_calls, default=FIRST - 1) + 1
    _calls[number] = c = {"name": name, "slot": quiet.slot, "wire": quiet.wire, "began": quiet.began, "done": done}
    return _said(f"{name} is still busy; nothing was stopped. {_stands(c)} Is that normal for this work (a big file, a long analysis)? Then wait on: program, op wait, number {number}, with seconds up to {LONGEST}, as often as it takes, or do other steps meanwhile. "
                 f"Does it hang, op stop, number {number}. Do not send the same call again while it runs.", True)


def has(number) -> bool:
    try:
        return int(number) in _calls
    except (TypeError, ValueError):
        return False


def rows() -> str:
    _tidy()
    return "\n".join(f"{n}. {'ready' if c['slot'].done.is_set() else 'busy'} for {time.monotonic() - c['began']:.0f}s: {c['name']} (an MCP tool)" for n, c in _calls.items())


def newest() -> int:
    return max(_calls, default=0)


def program(op: str, number, seconds=None) -> Said:
    """The tool "program" for one of these."""
    number = int(number)
    c, op = _calls[number], str(op or "look").lower()
    if op == "stop":
        _drop(number, "the agent does not need it any more")
        return _said(f"The server of {c['name']} was told to stop. It is not known whether it did part of the work.")
    if op not in ("wait", "look"):
        raise ValueError("op is list, look, wait or stop.")
    end = time.monotonic() + (min(float(seconds or 60), LONGEST) if op == "wait" else 0)
    while not c["slot"].done.is_set() and time.monotonic() < end:
        c["slot"].done.wait(0.3)
    if not c["slot"].done.is_set():
        return _said(f"{c['name']} is still busy. {_stands(c)}", True)
    _calls.pop(number, None)
    return _said(c["done"](c["slot"]))
