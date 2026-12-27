"""Waits for the user to press Allow or Deny."""
from __future__ import annotations

import secrets
import threading

from . import live

WAIT_SECONDS = 600
_pending: dict[str, list] = {}


def wait(info: dict):
    """Generator: yields the question, then pings (so a closed page is noticed). Returns True (allowed), False (denied) or None (no answer in time)."""
    if callable(info.get("guard")):          # the security bot: has he said yes already? (core/guard.py)
        go, why, quote = yield from live.call("Looking whether you allowed this already", info["guard"])
        if go is True:
            yield {"type": "tool", "name": "security bot", "detail": f"you said: {quote}"[:200], "ok": True, "result": f"Not asked again. {why}"[:600]}
            return True
        info = dict(info, detail=f"{info.get('detail') or ''}\n\nWhy you are asked: {why}".strip())
    key = secrets.token_hex(8)
    entry = _pending[key] = [threading.Event(), False]
    try:
        yield dict({k: v for k, v in info.items() if not callable(v) and k != "wait"}, type="approve", id=key)
        for _ in range(int(info.get("wait") or WAIT_SECONDS)):
            if entry[0].wait(1):
                return entry[1]
            yield {"type": "ping"}
        return None                       # nobody answered
    finally:
        _pending.pop(key, None)


def answer(key: str, allowed: bool) -> None:
    entry = _pending.get(key)
    if not entry:
        raise ValueError("That question is no longer waiting.")
    entry[1] = allowed
    entry[0].set()
