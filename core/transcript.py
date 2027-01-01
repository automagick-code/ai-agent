"""Each chat's full history, tool steps included, kept between replies.

The browser only knows the texts. Without this, every file read and command from earlier replies was
gone at the next message (prompt fell from 38k to 8k). The start of the prompt (role and memories) is
kept too, so it stays the same and llama-server can reuse its cache; it is refreshed only at a cut."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import home, pictures, steer


def _file(base: Path, chat_id: str) -> Path | None:
    name = re.sub(r"[^\w\-]", "", chat_id)[:60]
    return home.kept(base) / "transcripts" / f"{name}.json" if name else None


def _said(messages: list) -> list[str]:
    """What the user typed, in order: how a saved history is matched to the browser's chat."""
    return [" ".join(pictures.words(str(m.get("content", "")).split("\n__NOTE__")[0].removeprefix(steer.PREFIX)).split())
            for m in messages if m.get("role") == "user"
            and not str(m.get("content", "")).startswith(("[app note]", "[app note, ", "[check]", "[Notes on", "[Older messages"))]


def load(base: Path, chat_id: str, browser: list) -> tuple[str, list] | None:
    """(saved system text, saved history) when it belongs to this chat as the browser shows it, else None.
    browser = the chat's messages, the newest user message last."""
    path = _file(base, chat_id)
    if not path or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    history = data.get("history") or []
    if not history or not _matches(_said(history), _said(browser[:-1])):
        return None
    return str(data.get("system", "")), history


def since(saved: list, browser: list) -> list[dict]:
    """What came into the chat after his last message without the model of this chat: results of timed jobs. They were missing before 0.61."""
    out = []
    for m in reversed(browser[:-1]):
        if m.get("role") == "user":
            break
        if str(m.get("content", "")).startswith("[Result of ") and not any(m["content"] == s.get("content") for s in saved):
            out.insert(0, {"role": "assistant", "content": m["content"]})
    return out


def _matches(saved: list, earlier: list) -> bool:
    """Same chat: the newest saved message is the browser's newest one before this, and every saved
    message is in the browser's chat in the same order (after a cut some early ones are gone)."""
    if not saved or not earlier or saved[-1] != earlier[-1]:
        return False
    rest = iter(earlier)
    return all(any(x == y for y in rest) for x in saved)


def tools(base: Path, chat_id: str) -> list:
    """The tool list this chat started with. It stands at the start of the prompt, so it stays the same until a cut."""
    path = _file(base, chat_id)
    try:
        found = json.loads(path.read_text(encoding="utf-8")).get("tools")
        return found if isinstance(found, list) else []
    except (OSError, ValueError, AttributeError):
        return []


def save(base: Path, chat_id: str, system: str, history: list, specs: list | None = None) -> None:
    path = _file(base, chat_id)
    if not path:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"system": system, "history": history, "tools": specs or []}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def forget(base: Path, chat_id: str) -> None:
    path = _file(base, chat_id)
    if path and path.is_file():
        path.write_text("{}", encoding="utf-8")
    from . import thinking
    thinking.forget(base, chat_id)
