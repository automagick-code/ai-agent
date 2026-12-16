"""The date. A model has no clock: without this it makes one up (two saved memories said 12-19 on 12-14)."""
from __future__ import annotations

import datetime
import re


def now() -> datetime.datetime:
    return datetime.datetime.now().astimezone()


def say() -> str:
    return now().strftime("Now: %A %Y-%m-%d, %H:%M (this PC's clock).")


def ahead(text: str) -> str:
    """The first date in text that has not come yet, or ""."""
    today = now().date()
    for found in re.finditer(r"\b(20\d\d)-(\d\d)-(\d\d)\b", str(text)):
        try:
            if datetime.date(*map(int, found.groups())) > today:
                return found[0]
        except ValueError:
            continue
    return ""
