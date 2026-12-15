"""Remembers which long-task goal belongs to which chat, so it survives a restart."""
from __future__ import annotations

import json
from pathlib import Path

from .longtask import LongTask


def _read(base: Path) -> dict:
    try:
        data = json.loads((base / "config" / "long_goals.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(base: Path, data: dict) -> None:
    path = base / "config" / "long_goals.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def open_for(base: Path, chat_id: str) -> LongTask:
    """This chat's task list (empty if it has no goal yet)."""
    (base / "config").mkdir(parents=True, exist_ok=True)
    task = LongTask(str(base / "config" / "memory.db"))
    task.chat_id = chat_id
    goal_id = _read(base).get(chat_id)
    if goal_id is not None:
        task.resume(goal_id)
    return task


def remember(base: Path, chat_id: str, goal_id: int) -> None:
    data = _read(base)
    data[chat_id] = goal_id
    _write(base, data)


def forget_goal(base: Path, goal_id: int) -> None:
    """A deleted goal: no chat may point at its number any more (the database reuses numbers)."""
    _write(base, {chat: goal for chat, goal in _read(base).items() if goal != goal_id})


def forget(base: Path, chat_id: str) -> None:
    data = _read(base)
    if data.pop(chat_id, None) is not None:
        _write(base, data)
