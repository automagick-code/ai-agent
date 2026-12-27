"""Notes the user sends while the model is working."""
from __future__ import annotations

import re
import threading

PREFIX = "(The user adds this while you are working. Take it into account and carry on.)\n"
STOP = re.compile(r"^\W*(?:please\s+|ok(?:ay)?\W+|no\W+|wait\W+|hey\W+)*(?:stop|halt|pause|quit|abort|cancel|enough|never\s?mind|hold on|leave it|that'?s enough)\b", re.I)
_lock = threading.Lock()
_open: dict[str, "Inbox"] = {}


class Inbox:
    def __init__(self) -> None:
        self._notes: list[str] = []
        self.stopped = False              # the newest note told it to stop: then nobody pushes it to go on

    def waiting(self) -> bool:
        return bool(self._notes)

    def take(self) -> list[dict]:
        with _lock:
            notes, self._notes = self._notes, []
        self.stopped = any(STOP.search(text) for text in notes) or (self.stopped and not notes)
        return [{"role": "user", "content": PREFIX + text} for text in notes]


def open_for(chat_id: str) -> Inbox:
    with _lock:
        box = _open.setdefault(chat_id, Inbox())      # a chat that waits for its turn has one already (core/turns.py)
    return box


def close(chat_id: str, box: Inbox) -> None:
    with _lock:
        if _open.get(chat_id) is box:
            del _open[chat_id]


def add(chat_id: str, text: str) -> bool:
    """False = nothing is working on this chat, so the note would go nowhere."""
    with _lock:
        box = _open.get(chat_id)
        if box:
            box._notes.append(text)
    return box is not None


def any_busy() -> bool:
    """Is a reply being made in any chat?"""
    with _lock:
        return bool(_open)


def busy(chat_id: str) -> bool:
    """Is a reply being made in this chat?"""
    with _lock:
        return chat_id in _open
