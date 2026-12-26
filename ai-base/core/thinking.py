"""The model's thinking, saved per chat (config/thinking/<chat>.jsonl), so a run can be read afterwards: what it thought before each
call, not only what it did. One line per block of thinking: {"turn": n, "time": ..., "text": ...}. turn = the number of the model's
reply in the chat's transcript (config/transcripts/<chat>.json, counting assistant messages from 1), so the two line up.
User 12-19: "very hard to troubleshoot what the model is doing if you can't see what it's been thinking"."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import home

LIMIT = 20_000_000          # bytes per chat; past this, nothing more is written


def _file(base: Path, chat_id: str) -> Path | None:
    name = re.sub(r"[^\w\-]", "", str(chat_id or ""))[:60]
    return home.kept(base) / "thinking" / f"{name}.jsonl" if name else None


class Recorder:
    """Fed every event of a reply; writes each block of thinking when the next non-thinking event comes (or at the end)."""

    def __init__(self, base: Path, chat_id: str, messages: list):
        self.path, self.messages, self.buf = _file(base, chat_id), messages, []

    def feed(self, ev: dict) -> None:
        if ev.get("type") == "reasoning":
            self.buf.append(str(ev.get("text") or ""))
        elif self.buf and ev.get("type") in ("content", "tool", "finish", "usage", "status"):
            self.flush()

    def flush(self) -> None:
        text, self.buf = "".join(self.buf).strip(), []
        if not text or not self.path:
            return
        turn = sum(1 for m in self.messages if m.get("role") == "assistant") + 1
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.is_file() and self.path.stat().st_size > LIMIT:
                return
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"turn": turn, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "text": text}, ensure_ascii=False) + "\n")
        except OSError:
            pass                                    # saving thinking must never break a reply


def read(base: Path, chat_id: str) -> dict[int, str]:
    """turn -> all thinking written in that turn."""
    out: dict[int, str] = {}
    path = _file(base, chat_id)
    if not path or not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        out[int(row.get("turn", 0))] = (out.get(int(row.get("turn", 0)), "") + "\n" + str(row.get("text", ""))).strip()
    return out


def forget(base: Path, chat_id: str) -> None:
    path = _file(base, chat_id)
    try:
        if path and path.is_file():
            path.write_text("", encoding="utf-8")
    except OSError:
        pass
