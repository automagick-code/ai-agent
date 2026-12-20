"""Decides when the app window is gone, so the app can stop the model and exit.

A reload sends 'closed' then immediately pings again, so a short grace period tells a reload
from a real close. There is no silence limit by default (user 12-19: the app may sit idle forever, and browsers put
idle windows to sleep); a closed window still ends the app after the grace period.
"""
from __future__ import annotations

import time
from typing import Callable


class Presence:
    def __init__(self, clock: Callable[[], float] = time.monotonic, first_wait: float = 120,
                 silent_limit: float = float("inf"), close_grace: float = 6) -> None:
        self.clock, self.first_wait = clock, first_wait
        self.silent_limit, self.close_grace = silent_limit, close_grace
        self.born = clock()
        self.last: float | None = None
        self.closed_at: float | None = None

    def ping(self) -> None:
        self.last, self.closed_at = self.clock(), None

    def closed(self) -> None:
        self.closed_at = self.clock()

    def expired(self) -> bool:
        now = self.clock()
        if self.last is None:
            return now - self.born > self.first_wait
        if self.closed_at is not None and now - self.closed_at > self.close_grace:
            return True
        return now - self.last > self.silent_limit
