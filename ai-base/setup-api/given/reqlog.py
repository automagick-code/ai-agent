"""Keeps the last 200 model requests in memory (never written to disk: prompts are private)."""
from __future__ import annotations

import collections
import json
import re
import threading
import time

PATHS = ("/v1/chat/completions", "/v1/completions", "/v1/messages", "/v1/responses", "/completion",
         "/v1/embeddings")


def _preview(body: bytes) -> str:
    try:
        data = json.loads(body)
        messages = data.get("messages") or data.get("input")
        text = messages[-1].get("content") if isinstance(messages, list) else data.get("prompt") or messages
        if isinstance(text, list):
            text = " ".join(str(p.get("text", "")) for p in text if isinstance(p, dict))
        return str(text or "")[:2000]
    except (ValueError, AttributeError, TypeError, IndexError):
        return ""


class Log:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: collections.deque = collections.deque(maxlen=200)
        self._next = 1

    def begin(self, method: str, path: str, body: bytes | None) -> dict | None:
        path = path.split("?")[0]
        if method != "POST" or path not in PATHS:
            return None
        with self._lock:
            item = {"id": self._next, "endpoint": path, "state": "running", "started": time.time(),
                    "seconds": None, "status": None, "prompt": _preview(body or b""), "prompt_tokens": None,
                    "output_tokens": None, "tokens_per_second": None, "stop": None, "_tail": b""}
            self._next += 1
            self._items.appendleft(item)
        return item

    def feed(self, item: dict | None, chunk: bytes) -> None:
        if item is not None:
            item["_tail"] = (item["_tail"] + chunk)[-65536:]

    def end(self, item: dict | None, status: int | None, cancelled: bool = False) -> None:
        if item is None:
            return
        tail = item["_tail"].decode("utf-8", "replace")

        def last(pattern):
            found = re.findall(pattern, tail)
            return found[-1] if found else None

        speed = last(r'"predicted_per_second"\s*:\s*([\d.]+)')
        prompt, output = last(r'"prompt_tokens"\s*:\s*(\d+)') or last(r'"prompt_n"\s*:\s*(\d+)'), \
            last(r'"completion_tokens"\s*:\s*(\d+)') or last(r'"predicted_n"\s*:\s*(\d+)')
        item.update(status=status, seconds=round(time.time() - item["started"], 2),
                    state="cancelled" if cancelled else "completed" if status == 200 else "error",
                    tokens_per_second=round(float(speed), 1) if speed else None,
                    prompt_tokens=int(prompt) if prompt else None, output_tokens=int(output) if output else None,
                    stop=last(r'"finish_reason"\s*:\s*"(\w+)"'), _tail=b"")

    def items(self) -> list[dict]:
        with self._lock:
            return [{k: v for k, v in i.items() if k != "_tail"} for i in self._items]


log = Log()
