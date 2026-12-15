"""Chat with the running llama-server (OpenAI-style streaming endpoint)."""
from __future__ import annotations

import contextlib
import json
import time
import urllib.error
import urllib.request
from typing import Any, Iterator

from . import lastsent, live

from . import usage


def validate_messages(messages: Any) -> list[dict[str, str]]:
    if not isinstance(messages, list) or not messages:
        raise ValueError("Send a message first.")
    clean = []
    for m in messages:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant", "system"):
            raise ValueError("The conversation contains an invalid message.")
        content = m.get("content")
        if not isinstance(content, str) or len(content) > 400_000:
            raise ValueError("A message is empty or too long.")
        clean.append({"role": m["role"], "content": content})
    return clean


def stream_chat(port: int, messages: list[dict[str, str]], max_tokens: int | None = None,
                timeout: float = 900) -> Iterator[dict[str, Any]]:
    """Yield {'type': 'reasoning'|'content'|'finish', ...} events. Raises ValueError on failure."""
    body: dict[str, Any] = {"messages": messages, "stream": True, "stream_options": {"include_usage": True},
                            "id_slot": 0}   # same slot every time: the saved prompt is reused
    if max_tokens:
        body["max_tokens"] = max_tokens
    lastsent.save(body)
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    started = time.monotonic()
    try:
        with contextlib.closing(live.lines(req, timeout)) as response:
            for raw in response:
                if raw is None:
                    yield live.status("Waiting for the model", time.monotonic() - started)
                    continue
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    parsed = json.loads(data)
                    choice = (parsed.get("choices") or [{}])[0]
                except ValueError:
                    continue
                filled = usage.event(parsed)
                if filled:
                    yield filled
                delta = choice.get("delta") or {}
                if isinstance(delta.get("reasoning_content"), str) and delta["reasoning_content"]:
                    yield {"type": "reasoning", "text": delta["reasoning_content"]}
                if isinstance(delta.get("content"), str) and delta["content"]:
                    yield {"type": "content", "text": delta["content"]}
                if choice.get("finish_reason"):
                    yield {"type": "finish", "reason": choice["finish_reason"]}
    except urllib.error.HTTPError as exc:
        raise ValueError(f"llama-server returned HTTP {exc.code}: "
                         f"{exc.read().decode('utf-8', 'replace')[-600:]}") from exc
    except OSError as exc:
        raise ValueError(f"Could not reach the model server: {exc}") from exc
