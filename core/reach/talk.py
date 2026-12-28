"""The chat behind a way: one that goes on until he writes /new. It is a chat like any other: the page shows it, and what he writes there counts here too."""
from __future__ import annotations

import json
import time

from .. import steer, transcript
from . import MARK

MOST = 60


def chat(keep) -> str:
    """Its number; a new one when there is none."""
    if not (now := keep("chat")):
        now = f"{MARK}{keep.way}"[:26] + f"-{int(time.time() * 1000)}"      # the time stays whole: two chats in one second must not be one
        keep.put(chat=now, log=[], begun=time.strftime("%b %d, %H:%M"))
    return now


def title(keep, way) -> str:
    return f"{way.title}, {keep('begun', '')}".strip(", ")


def new(keep) -> None:
    keep.put(chat=None, log=[])


def before(base, id_: str, keep) -> list[dict]:
    """What was said until now, as a page would send it: out of the kept history, so that messages he wrote at the PC are in it; without one (a model without tools), out of the short log."""
    try:
        history = json.loads(transcript._file(base, id_).read_text(encoding="utf-8")).get("history") or []
    except (OSError, ValueError, AttributeError):
        history = []
    out = []
    for m in history:
        text = str(m.get("content") or "")
        if m.get("role") == "user" and transcript._said([m]):
            out.append({"role": "user", "content": text.split("\n__NOTE__")[0].removeprefix(steer.PREFIX)})
        elif m.get("role") == "assistant" and not m.get("tool_calls") and text.strip():
            out.append({"role": "assistant", "content": text})
    return out if any(m["role"] == "user" for m in out) else [dict(m) for m in keep("log", [])]


def add(keep, his: str, answer: str) -> None:
    keep.put(log=[*keep("log", []), {"role": "user", "content": his[:20_000]}, {"role": "assistant", "content": answer[:20_000]}][-MOST:])
