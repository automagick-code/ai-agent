"""Waits for the user to press Allow or Deny."""
from __future__ import annotations

import secrets
import threading

WAIT_SECONDS = 600
_pending: dict[str, list] = {}


def wait(info: dict):
    """Generator: yields the question, then pings (so a closed page is noticed). Returns True if allowed."""
    key = secrets.token_hex(8)
    entry = _pending[key] = [threading.Event(), False]
    try:
        yield dict(info, type="approve", id=key)
        for _ in range(WAIT_SECONDS):
            if entry[0].wait(1):
                break
            yield {"type": "ping"}
        return entry[1]
    finally:
        _pending.pop(key, None)


def answer(key: str, allowed: bool) -> None:
    entry = _pending.get(key)
    if not entry:
        raise ValueError("That question is no longer waiting.")
    entry[1] = allowed
    entry[0].set()
