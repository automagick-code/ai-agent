"""Remembers notes and rules, and what went wrong with a command and what worked instead."""
from __future__ import annotations

import re
from pathlib import Path

from . import memo
from .store import JsonStore

KEEP, SHOW = 40, 6
KIND = {"notes": "constraint", "lessons": "lesson", "findings": "project_fact"}      # how each list is filed in memory


def _store(base: Path) -> JsonStore:
    return JsonStore(base / "config" / "agent_state.json", {"lessons": []})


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
            _migrate(self.base)
            memo.add(self.base, KIND["lessons"], lesson)
            for old in memo.items(self.base, KIND["lessons"])[:-KEEP]:
                memo.remove(old["id"])
        self.failed = None


def _migrate(base: Path) -> None:
    """Older versions kept notes and lessons in a JSON file: move them into memory once."""
    data = _store(base).load()
    moved = {}
    for kind in KIND:
        if data.get(kind):
            for text in data[kind]:
                memo.add(base, KIND[kind], text)
            moved[kind] = []
    if moved:
        _store(base).update(**moved)


def get(base: Path) -> dict:
    _migrate(base)
    data = _store(base).load()
    lists = {kind: [m["value"] for m in memo.items(base, KIND[kind])] for kind in KIND}
    return dict(lists, off=data.get("off") or [], pins=data.get("pins") or [])


def _clear_junk(base: Path) -> None:
    """Once: put away the old task-by-task findings (archived, pinned ones stay) and the stale plan."""
    data = _store(base).load()
    if data.get("junk_cleared"):
        return
    pins = set(data.get("pins") or [])
    for item in memo.items(base, KIND["findings"]):
        if item["value"] not in pins:
            memo.remove(item["id"])
    _store(base).update(junk_cleared=True, plan="")


def ensure_notes(base: Path, project) -> None:
    """The first time, write down what "ai agent" means. After that the user owns the list."""
    _clear_junk(base)
    data = _store(base).load()
    if data.get("notes") is None:
        memo.add(base, KIND["notes"], f'"ai agent" means the project folder {project}')
        _store(base).update(notes=[])


def add_note(base: Path, text: str, reason: str = "") -> str:
    text = " ".join(str(text).split())[:300]
    if not text:
        raise ValueError("Nothing to remember.")
    reason = " ".join(str(reason or "").split())[:200]
    if reason:
        text += f" (why: {reason})"
    _migrate(base)
    memo.add(base, KIND["notes"], text)
    return "Remembered."


def delete(base: Path, kind: str, index: int) -> None:
    if kind not in KIND:
        raise ValueError("Unknown list.")
    _migrate(base)
    found = memo.items(base, KIND[kind])
    if 0 <= index < len(found):
        memo.remove(found[index]["id"])


def edit(base: Path, kind: str, index: int, text: str) -> None:
    text = " ".join(str(text).split())[:500]
    found = memo.items(base, KIND.get(kind, ""))
    if not text or not 0 <= index < len(found):
        raise ValueError("Nothing to change.")
    old = found[index]["value"]
    memo.remove(found[index]["id"])
    memo.add(base, KIND[kind], text)
    data = _store(base).load()
    for flag in ("off", "pins"):                      # ticks follow the new wording
        _store(base).update(**{flag: [text if x == old else x for x in data.get(flag) or []]})


def _flag(base: Path, name: str, text: str, on: bool) -> None:
    rest = [x for x in get(base)[name] if x != text]
    _store(base).update(**{name: rest + [text] if on else rest})


def toggle(base: Path, text: str, on: bool) -> None:
    """A switched-off note or lesson is kept but not sent to the model."""
    _flag(base, "off", text, not on)


def pin(base: Path, text: str, on: bool) -> None:
    """A pinned entry is always sent and never cleaned up."""
    _flag(base, "pins", text, on)


def cleanup(base: Path, apply: bool) -> list[str]:
    """Repeats, and old unpinned lessons and findings. Returns them; removes them when apply."""
    pins, doomed = set(get(base)["pins"]), []
    for kind, keep in (("notes", None), ("lessons", 20), ("findings", 30)):
        seen, kept = set(), 0
        for item in reversed(memo.items(base, KIND[kind])):        # newest first
            same = " ".join(re.findall(r"\w+", item["value"].lower()))
            if item["value"] not in pins and (same in seen or (keep is not None and kept >= keep)):
                doomed.append(item)
            else:
                kept += 1
            seen.add(same)
    if apply:
        for item in doomed:
            memo.remove(item["id"])
    return [d["value"] for d in doomed]


def note(base: Path, job: str | None = None) -> str:
    """Standing notes are always sent. With a job, only the lessons that match it."""
    data = get(base)
    off = set(data["off"])
    notes = [x for x in data["notes"] if x not in off]
    lessons = [x for x in data["lessons"] if x not in off]
    pinned = [x for x in data["lessons"] + data["findings"] if x in data["pins"] and x not in off]
    lessons = lessons[-SHOW:] if job is None else memo.related(lessons, job, SHOW)
    lessons = [x for x in lessons if x not in pinned]
    text = ""
    if notes:
        text += "\nThings to remember:\n" + "\n".join("- " + x for x in notes[-20:])
    if lessons:
        text += "\nLessons from earlier commands:\n" + "\n".join("- " + x for x in lessons)
    if pinned:
        text += "\nPinned:\n" + "\n".join("- " + x for x in pinned)
    return text
