"""One question of a short test to the model, the way the app asks: streamed, with the thinking the model comes with, and a limit on it like the planner's (core/planner.py). No slot is named, so what a chat has read stays."""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request

from .. import asker, sendable
from . import bank

SECONDS = 900                                         # a slow model may take its time: how fast it is, the speed test says. The limit that counts is that of the tokens
ENOUGH = "\n\nEnough. I write the answer now, with what I found out so far.\n"


class Dropped(Exception):
    """Broken off for him. It is done again later."""


class Refused(Exception):
    """The server did not take the question: no fault of the answer, so it does not count."""


def body(case: bank.Case, q: bank.Q) -> dict:
    think = bank.THINK[case.level]
    said = [{"role": "system", "content": q.system}] if q.system else []
    said += list(q.before) + ([{"role": "user", "content": bank.asked(q)}] if q.text else [])      # without a text it goes on after the answer of a tool
    if q.picture:
        from .sight_1 import DIR
        data = base64.b64encode((DIR / f"{q.picture}.jpg").read_bytes()).decode()
        said[-1] = {"role": "user", "content": [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}}, {"type": "text", "text": bank.asked(q)}]}
    out = {"messages": said, "stream": True, "stream_options": {"include_usage": True}, "max_tokens": think + bank.ANSWER, "reasoning_budget_tokens": think, "reasoning_budget_message": ENOUGH}
    if q.shape:
        out["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": q.shape}}
    if q.tools:
        out["tools"] = q.tools
    return out


def one(port: int, case: bank.Case, q: bank.Q, stop=lambda: False, seconds: float = SECONDS) -> dict:
    """{"text", "think", "calls": [{"name", "args"}], "tokens", "seconds", "cut"}. Raises Dropped or Refused."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=sendable.body(body(case, q)), headers=asker.headers(), method="POST")
    said, calls, tokens, parts, end, began, looked = {"text": "", "think": ""}, {}, 0, 0, "", time.monotonic(), 0.0
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            for raw in response:
                now = time.monotonic()
                if now - looked > .5:                 # looking whether he is back reads a file: not at every word
                    looked = now
                    if stop():
                        raise Dropped()
                    if now - began > seconds:
                        end = "time"
                        break
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                got = json.loads(line[5:])
                if got.get("error"):
                    raise Refused(str(got["error"])[:300])
                tokens = (got.get("timings") or {}).get("predicted_n") or (got.get("usage") or {}).get("completion_tokens") or tokens
                choice = (got.get("choices") or [{}])[0]
                delta, end = choice.get("delta") or {}, choice.get("finish_reason") or end
                said["text"] += delta.get("content") or ""
                said["think"] += delta.get("reasoning_content") or ""
                parts += bool(delta)
                for c in delta.get("tool_calls") or []:
                    at = calls.setdefault(c.get("index", 0), {"name": "", "args": ""})
                    f = c.get("function") or {}
                    at["name"] += f.get("name") or ""
                    at["args"] += f.get("arguments") or ""
    except urllib.error.HTTPError as exc:
        raise Refused(f"{exc.code}: {exc.read()[:300].decode('utf-8', 'replace')}") from exc
    except (OSError, ValueError) as exc:              # it went away under us
        raise Refused(f"{type(exc).__name__}: {exc}") from exc
    if not end:
        raise Refused("the answer broke off")
    return {**said, "calls": [{"name": c["name"], "args": _args(c["args"])} for _i, c in sorted(calls.items())], "tokens": tokens or parts, "seconds": round(time.monotonic() - began, 1), "cut": end in ("length", "time")}


def _args(text: str):
    try:
        return json.loads(text or "{}")
    except ValueError:
        return text
