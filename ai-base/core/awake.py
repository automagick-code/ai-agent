"""The PC does not fall asleep while a reply is being worked on (his go, 12-26). The screen may go dark. Only Windows; elsewhere nothing happens."""
from __future__ import annotations

import os
import threading

_door, _busy = threading.Condition(), [0]
_alive: list = []


def _nudge() -> None:
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(1)      # "the system is needed": starts the clock for sleeping anew


def _keep() -> None:
    while True:
        with _door:
            while not _busy[0]:
                _door.wait()
        _nudge()
        with _door:
            _door.wait(30)


def begin() -> None:
    with _door:
        _busy[0] += 1
        if not _alive:
            _alive.append(threading.Thread(target=_keep, daemon=True))
            _alive[0].start()
        _door.notify_all()


def end() -> None:
    with _door:
        _busy[0] = max(0, _busy[0] - 1)
