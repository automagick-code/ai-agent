"""Remembers what went wrong with a command and what worked instead, and the current plan."""
from __future__ import annotations

import re
from pathlib import Path

from .store import JsonStore

KEEP, SHOW = 40, 6


def _store(base: Path) -> JsonStore:
    return JsonStore(base / "config" / "agent_state.json", {"lessons": [], "plan": ""})


def _words(command: str) -> set[str]:
    return {w.lower() for w in re.split(r"[\s\"'\\/&|<>=]+", command)[1:] if len(w) > 3 and not w.startswith("-")}


class Tracker:
    """One per reply: pairs a failed command with the next similar one that works."""

    def __init__(self, base: Path) -> None:
        self.base, self.failed = base, None

    def failure(self, command: str, error: str) -> None:
        lines = [line.strip() for line in error.splitlines() if line.strip()]
        self.failed = (command, (lines[1] if len(lines) > 1 else lines[0] if lines else "failed")[:160])

    def success(self, command: str) -> None:
        if self.failed and command != self.failed[0] and _words(command) & _words(self.failed[0]):
            lesson = f"`{self.failed[0][:160]}` failed ({self.failed[1]}). This worked: `{command[:160]}`"
            data = _store(self.base).load()
            lessons = [x for x in data.get("lessons") or [] if x != lesson] + [lesson]
            _store(self.base).update(lessons=lessons[-KEEP:])
        self.failed = None


def get(base: Path) -> dict:
    data = _store(base).load()
    return {"lessons": data.get("lessons") or [], "plan": data.get("plan") or "", "notes": data.get("notes") or [],
            "off": data.get("off") or []}


def ensure_notes(base: Path, project) -> None:
    """The first time, write down what "ai agent" means. After that the user owns the list."""
    if _store(base).load().get("notes") is None:
        _store(base).update(notes=[f'"ai agent" means the project folder {project}'])


def add_note(base: Path, text: str) -> str:
    text = " ".join(str(text).split())[:300]
    if not text:
        raise ValueError("Nothing to remember.")
    notes = [n for n in get(base)["notes"] if n != text] + [text]
    _store(base).update(notes=notes[-60:])
    return "Remembered."


def delete(base: Path, kind: str, index: int) -> None:
    if kind not in ("notes", "lessons"):
        raise ValueError("Unknown list.")
    items = list(get(base)[kind])
    if 0 <= index < len(items):
        del items[index]
        _store(base).update(**{kind: items})


def toggle(base: Path, text: str, on: bool) -> None:
    """A switched-off note or lesson is kept but not sent to the model."""
    off = [x for x in get(base)["off"] if x != text]
    _store(base).update(off=off if on else off + [text])


def set_plan(base: Path, plan: str) -> str:
    _store(base).update(plan=str(plan)[:2000])
    return "Plan saved."


def note(base: Path) -> str:
    data = _store(base).load()
    text = ""
    off = set(data.get("off") or [])
    for kind in ("notes", "lessons"):
        data[kind] = [x for x in data.get(kind) or [] if x not in off]
    if data.get("notes"):
        text += "\nThings to remember:\n" + "\n".join("- " + x for x in data["notes"][-20:])
    if data.get("lessons"):
        text += "\nLessons from earlier commands:\n" + "\n".join("- " + x for x in data["lessons"][-SHOW:])
    if data.get("plan"):
        text += ("\nYour saved plan (ignore it if the user has moved to something else):\n" + data["plan"])
    return text
