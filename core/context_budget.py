"""Keeps a plain chat inside the model's context. Does nothing until it is getting full. (A chat with tools is cleared by core/stack.py.)"""
from __future__ import annotations

from typing import Callable

from . import pictures


def estimate(messages: list) -> int:
    return pictures.estimate(messages, True)


def fit(messages: list, ctx: int | None, start: float = 0.70, summarize: Callable[[list], str] | None = None, keep: float = 0.15) -> list:
    """start = how full (0-1) before it acts; keep = how full it is after one cut (0.15: 70% -> 15%).
    A big, rare cut: the prompt's start changes, and is read again, only once per cut.
    summarize turns the removed messages into short notes; without it they are just dropped."""
    if not ctx or estimate(messages) < ctx * start:
        return messages
    head = [m for m in messages if m["role"] == "system"][:1]
    left, dropped = [m for m in messages if m not in head], []
    reserve = getattr(summarize, "reserve", None)
    room = ctx * min(max(keep, 0.05), start) - estimate(head) - (reserve(messages) if reserve else 800)
    while len(left) > 2 and estimate(left) > room:
        dropped.append(left.pop(0))
    if not dropped:
        return messages
    try:
        summary = summarize(dropped).strip() if summarize else ""
    except Exception:                                 # a failed summary must never stop the chat
        summary = ""
    text = f"[Notes on the older part of this conversation, which was removed to save space]\n{summary}" if summary else "[Older messages were removed to save space.]"
    return [*head, {"role": "user", "content": text}, *left]
