"""The date. A model has no clock: without this it makes one up (two saved memories said 12-19 on 12-14)."""
from __future__ import annotations

import datetime


def now() -> datetime.datetime:
    return datetime.datetime.now().astimezone()


def say() -> str:
    return now().strftime("Now: %A %Y-%m-%d, %H:%M (this PC's clock).")


def under(message: str) -> str:
    """His message with the date below it. The mark says where his own words end (core/transcript.py, core/stack_chat.py)."""
    return f"{message}\n__NOTE__ [app note] {say()}"
