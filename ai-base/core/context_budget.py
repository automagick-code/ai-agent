"""Keeps a conversation inside the model's context. Does nothing until it is getting full."""
from __future__ import annotations

import json
from typing import Callable

KEEP_RESULTS = 3               # newest tool results stay complete
SHORT = 300


def estimate(messages: list, specs: list | None = None) -> int:
    return (len(json.dumps(messages)) + len(json.dumps(specs or []))) // 3


def _groups(messages: list) -> list[list]:
    """A tool request and its results stay together."""
    groups: list[list] = []
    for m in messages:
        if m["role"] == "tool" and groups:
            groups[-1].append(m)
        else:
            groups.append([m])
    return groups


def fit(messages: list, specs: list, ctx: int | None, start: float = 0.70, keep_first: bool = True,
        summarize: Callable[[list], str] | None = None) -> list:
    """start = how full (0-1) before it acts. keep_first keeps the original request (agent jobs).
    summarize turns the removed messages into short notes; without it they are just dropped."""
    if not ctx or estimate(messages, specs) < ctx * start:
        return messages
    target = max(start - 0.2, 0.25)
    results = [i for i, m in enumerate(messages) if m["role"] == "tool"]
    old = set(results[:-KEEP_RESULTS])
    messages = [dict(m, content=m["content"][:SHORT] + "\n[trimmed. Run the tool again if you need it.]")
                if i in old and len(m["content"]) > SHORT + 60 else m for i, m in enumerate(messages)]
    head = [m for m in messages if m["role"] == "system"][:1]
    groups = _groups([m for m in messages if m not in head])
    goal = next((g for g in groups if g[0]["role"] == "user"), []) if keep_first else []
    latest = next((g for g in reversed(groups) if g[0]["role"] == "user"), [])
    keep = [g for g in groups if g is not goal]
    dropped: list[list] = []
    reserve = getattr(summarize, "reserve", None)
    placeholder = [{"role": "user", "content": "x" * (reserve(messages) * 3 if reserve else 2400)}]

    def build(note: list) -> list:
        return head + goal + note + [m for g in keep for m in g]

    while estimate(build(placeholder), specs) > ctx * target:
        victim = next((g for g in keep[:-2] if g is not latest), None)
        if victim is None:
            break
        keep = [g for g in keep if g is not victim]
        dropped.append(victim)
    if not dropped:
        return build([])
    summary = ""
    if summarize:
        try:
            summary = summarize([m for g in dropped for m in g]).strip()
        except Exception:                 # a failed summary must never stop the chat
            summary = ""
    text = ("[Notes on the older part of this conversation, which was removed to save space]\n" + summary
            if summary else "[Older messages were removed to save space. Follow your plan.]")
    return build([{"role": "user", "content": text}])
