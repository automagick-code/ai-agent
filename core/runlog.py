"""Append one chat session to logs/last-run.md.

record(base, messages, events) is a generator that yields every
event unchanged.  When the stream ends it appends a summary line
to base/logs/last-run.md (max 200 lines, 300 chars/item).
A logging failure is swallowed so it never breaks the chat.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

# ---------- helpers --------------------------------------------------------

def _safe(path: str) -> str:
    """Cut to 300 chars, collapse whitespace."""
    t = " ".join(str(path).split())
    return t[:300]


def _cut(line: str) -> str:
    """Cut a full line to 300 chars."""
    return line[:300]


def _user_msg(messages: list) -> str:
    """Newest user message (the last one that matters)."""
    for m in reversed(messages):
        if m.get("role") == "user":
            return _safe(str(m.get("content", "")).split("\n__NOTE__")[0])
    return "(none)"


# ---------- public API -----------------------------------------------------

def record(base: Path, messages: list, events, trial: bool = True) -> any:
    """Generator: yield every event, then write a summary when done."""
    tools: list[dict] = []
    finish_reason: str = ""
    final_reply: str = ""
    errors: list[str] = []

    try:
        for ev in events:
            etype = ev.get("type")
            if etype == "tool":
                tools.append({
                    "name": _safe(ev.get("name", "")),
                    "detail": _safe(ev.get("detail", "")),
                    "ok": ev.get("ok"),
                    "result": _safe(ev.get("result", "")),
                })
            elif etype == "finish":
                finish_reason = _safe(ev.get("reason", ""))
            elif etype == "content":
                final_reply += ev.get("text", "")
            yield ev

    except Exception as exc:
        errors.append(_safe(f"{type(exc).__name__}: {exc}"))
        raise               # the screen must still show the error
    finally:
        _write(base, messages, tools, errors, finish_reason, final_reply, trial)


def _write(base, messages, tools, errors, finish_reason, final_reply, trial=True) -> None:
    """Write the summary. Best effort."""
    try:
        logs = base / "logs"                          # not docs/: that goes to git, and this holds words of the chat
        if not logs.is_dir() or not trial:            # a real run leaves nothing in the agent's folder
            return
        md = logs / "last-run.md"
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines: list[str] = []
        lines.append(f"## {now}")
        lines.append(_cut(f"user: {_user_msg(messages)}"))
        for t in tools:
            lines.append(_cut(f"tool: {t['name']} | {_safe(t['detail'])} | ok={t['ok']} | {_safe(t['result'])}"))
        if errors:
            for e in errors:
                lines.append(_cut(f"ERROR: {e}"))
        if finish_reason:
            lines.append(_cut(f"finish: {finish_reason}"))
        lines.append("reply (end): " + " ".join(final_reply.split())[-280:])
        lines.append("")  # blank separator

        old = md.read_text(encoding="utf-8", errors="replace") if md.exists() else ""
        all_lines = (old + "\n".join(lines)).splitlines()
        # keep newest 200 lines
        all_lines = all_lines[-200:]
        md.write_text("\n".join(all_lines) + "\n", encoding="utf-8")
    except Exception:
        pass  # never break the chat
