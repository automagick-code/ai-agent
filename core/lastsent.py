"""Keeps the last request sent to the model, for the "What the model sees" button."""
from __future__ import annotations

import json

_body: dict = {}


def save(body: dict) -> None:
    global _body
    _body = dict(body, messages=list(body.get("messages", [])))


def plain(content) -> str:
    """What a message says, as text. The page API keeps the last 30 requests as text: a picture in it is some megabytes of letters, so only a word stays of it."""
    if not isinstance(content, list):
        return str(content or "")
    return "".join(str(p.get("text") or "") if p.get("type") == "text" else " (the picture itself went along here)" for p in content if isinstance(p, dict))


def sizes(body: dict) -> str:
    """About how many tokens each part of the request takes."""
    part = {"instructions": 0, "tool list": len(json.dumps(body.get("tools", []))), "memory note": 0,
            "conversation": 0, "tool results": 0}
    for m in body["messages"]:
        content = plain(m.get("content"))
        if m.get("role") == "system":
            part["instructions"] += len(content)
        elif m.get("role") == "tool":
            part["tool results"] += len(content)
        else:
            talk, mark, note = content.partition("[app note]")
            part["conversation"] += len(talk) + len(json.dumps(m.get("tool_calls") or ""))
            part["memory note"] += len(mark) + len(note)
    return "Sizes (about, in tokens): " + ", ".join(f"{k} {v // 3}" for k, v in part.items())


def text() -> str:
    if not _body:
        return "Nothing has been sent since the app started."
    return render(_body)


def render(body: dict) -> str:
    """A whole request as readable text: every message and the tool names."""
    parts = []
    for m in body["messages"]:
        calls = "".join(f"\n[calls {c['function']['name']} {c['function']['arguments']}]" for c in m.get("tool_calls", []))
        parts.append(f"===== {m.get('role')} =====\n{plain(m.get('content'))}{calls}")
    names = ", ".join(t["function"]["name"] for t in body.get("tools", []))
    return sizes(body) + "\n\n" + "\n\n".join(parts) + f"\n\n===== tools offered =====\n{names or 'none'}"
