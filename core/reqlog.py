"""Keeps the last 200 model requests in memory (never written to disk: prompts are private)."""
from __future__ import annotations

import collections
import json
import re
import threading
import time

from . import lastsent

PATHS = ("/v1/chat/completions", "/v1/completions", "/v1/messages", "/v1/responses", "/completion",
         "/v1/embeddings")


def _request(body: bytes) -> dict:
    """Model name and system prompt, for the detail view."""
    try:
        data = json.loads(body)
        system = next((m.get("content") for m in data.get("messages") or [] if m.get("role") == "system"), "")
        return {"model": str(data.get("model") or "")[:200], "system": str(system or "")[:4000]}
    except (ValueError, AttributeError, TypeError):
        return {"model": "", "system": ""}


FULL = 30              # this many newest requests keep their full text
LIMIT = 4_000_000      # bytes of one reply kept


def _sent(body: bytes) -> str:
    try:
        return lastsent.render(json.loads(body))
    except (ValueError, KeyError, AttributeError, TypeError):
        return body.decode("utf-8", "replace")[:400_000]


def _reply(tail: str) -> tuple[str, str]:
    """(thinking, text and tool requests in full, model name) from a streamed or plain reply."""
    thought, text, calls, model = [], [], {}, ""
    for line in tail.splitlines():
        line = line[5:].strip() if line.startswith("data:") else line.strip()
        try:
            data = json.loads(line)
            model = data.get("model") or model
            choice = (data.get("choices") or [{}])[0]
            part = choice.get("delta") or choice.get("message") or {}
            thought.append(part.get("reasoning_content") or "")
            text.append(part.get("content") or "")
            for i, c in enumerate(part.get("tool_calls") or []):
                call = calls.setdefault(c.get("index", i), ["", ""])
                function = c.get("function") or {}
                call[0] += function.get("name") or ""
                call[1] += function.get("arguments") or ""
        except (ValueError, AttributeError, TypeError, IndexError):
            continue
    out = []
    if "".join(thought):
        out.append("[thinking]\n" + "".join(thought))
    if "".join(text):
        out.append("".join(text))
    out += [f"[tool request] {name} {arguments}" for name, arguments in calls.values()]
    return "\n\n".join(out), str(model)[:200]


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


def _live(i: dict) -> float | None:
    """Tokens a second over the last seconds, while it writes. None: it reads, or is over."""
    marks = list(i["_marks"])
    if i["state"] != "running" or len(marks) < 2 or time.time() - marks[-1][0] > 3 or marks[-1][0] - marks[0][0] < .3:
        return None
    return round((marks[-1][1] - marks[0][1]) / (marks[-1][0] - marks[0][0]), 1)


class Log:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: collections.deque = collections.deque(maxlen=200)
        self._next = 1

    def begin(self, method: str, path: str, body: bytes | None, asks: dict | None = None) -> dict | None:
        """asks: {who, part} (core/asker.py)."""
        path = path.split("?")[0]
        if method != "POST" or path not in PATHS:
            return None
        with self._lock:
            item = {"id": self._next, "endpoint": path, "who": "", "part": "", **(asks or {}), "state": "running", "started": time.time(),
                    "seconds": None, "status": None, "prompt": _preview(body or b""), "prompt_tokens": None,
                    "output_tokens": None, "tokens_per_second": None, "stop": None, "first": None,
                    "prompt_speed": None, "reply": "", **_request(body or b""), "sent": _sent(body or b""),
                    "_tail": b"", "_all": bytearray(), "_n": 0, "_marks": collections.deque()}
            self._next += 1
            self._items.appendleft(item)
            if len(self._items) > FULL:
                self._items[FULL].update(sent="(too old, no longer kept)", _all=bytearray())
        return item

    def feed(self, item: dict | None, chunk: bytes) -> None:
        if item is not None:
            if item["first"] is None:
                item["first"] = round(time.time() - item["started"], 2)
            item["_n"] += chunk.count(b"data:")       # one piece of a stream is one token
            item["_marks"].append((time.time(), item["_n"]))
            while len(item["_marks"]) > 2 and item["_marks"][-1][0] - item["_marks"][0][0] > 5:
                item["_marks"].popleft()
            item["_tail"] = (item["_tail"] + chunk)[-65536:]
            if len(item["_all"]) < LIMIT:
                item["_all"] += chunk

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
        reply, model = _reply(item["_all"].decode("utf-8", "replace"))
        read = last(r'"prompt_per_second"\s*:\s*([\d.]+)')
        item.update(reply=reply[:2000], full_reply=reply, model=item["model"] or model, prompt_speed=round(float(read), 1) if read else None)
        item.update(status=status, seconds=round(time.time() - item["started"], 2),
                    state="cancelled" if cancelled else "completed" if status == 200 else "error",
                    tokens_per_second=round(float(speed), 1) if speed else None,
                    prompt_tokens=int(prompt) if prompt else None, output_tokens=int(output) if output else None,
                    stop=last(r'"finish_reason"\s*:\s*"(\w+)"'), _tail=b"", _all=bytearray())

    def items(self) -> list[dict]:
        with self._lock:
            return [{**{k: v for k, v in i.items() if k not in ("_tail", "_all", "_n", "_marks", "sent", "full_reply")}, "live": _live(i)}
                    for i in self._items]

    def one(self, number: int) -> dict:
        """Everything sent and received for one request (the reply so far, if it is still running)."""
        with self._lock:
            item = next((i for i in self._items if i["id"] == number), None)
        if item is None:
            return {"sent": "", "reply": ""}
        running = item["state"] == "running"
        reply = _reply(bytes(item["_all"]).decode("utf-8", "replace"))[0] if running else item.get("full_reply", "")
        return {"sent": item["sent"], "reply": reply}


log = Log()