"""Keeps the last request sent to the model, for the "What the model sees" button."""
from __future__ import annotations

_body: dict = {}


def save(body: dict) -> None:
    global _body
    _body = dict(body, messages=list(body.get("messages", [])))


def text() -> str:
    if not _body:
        return "Nothing has been sent since the app started."
    parts = []
    for m in _body["messages"]:
        calls = "".join(f"\n[calls {c['function']['name']} {c['function']['arguments']}]" for c in m.get("tool_calls", []))
        parts.append(f"===== {m.get('role')} =====\n{m.get('content') or ''}{calls}")
    names = ", ".join(t["function"]["name"] for t in _body.get("tools", []))
    return "\n\n".join(parts) + f"\n\n===== tools offered =====\n{names or 'none'}"
