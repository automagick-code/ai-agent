"""What each cut removed from a chat, for the Memory page. Last 20 cuts per chat."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

KEEP = 20


def _file(config: Path, chat_id: str) -> Path | None:
    name = re.sub(r"[^A-Za-z0-9_-]", "", str(chat_id))[:60]
    return Path(config) / "cuts" / f"{name}.json" if name else None


def _preview(m: dict) -> dict:
    text = str(m.get("content") or "")
    calls = [c.get("function", {}).get("name", "") for c in m.get("tool_calls") or []]
    if calls:
        text = (text + " [calls " + ", ".join(calls) + "]").strip()
    return {"role": str(m.get("role") or ""), "chars": len(text), "text": text[:400]}


def record(config: Path, chat_id: str, before: list, after: list, size_before: int, size_after: int) -> None:
    path = _file(config, chat_id)
    if not path:
        return
    still = {json.dumps(m, sort_keys=True, default=str) for m in after}
    gone = [m for m in before if json.dumps(m, sort_keys=True, default=str) not in still]
    cuts = read(config, chat_id)
    cuts.append({"time": int(time.time() * 1000), "before": size_before, "after": size_after,
                 "removed": [_preview(m) for m in gone]})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cuts[-KEEP:], ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def read(config: Path, chat_id: str) -> list:
    path = _file(config, chat_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path and path.exists() else []
    except (OSError, ValueError):
        data = []
    return data if isinstance(data, list) else []
