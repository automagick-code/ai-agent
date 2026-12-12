"""Asks the loaded model to turn old messages into notes (uses the 'Compressor' role).

The notes grow with what is being removed (about 20%), and ALL of it is read, a piece at a time."""
from __future__ import annotations

import hashlib
import json
import urllib.request

_cache: dict[str, str] = {}
SHARE = 5                      # notes are about 1/5 of the removed text
LOW, HIGH = 1000, 12000        # tokens
PER_MESSAGE = 6000             # characters; one huge tool result must not fill a whole piece


def budget(tokens: int, ctx: int) -> int:
    """How many tokens the notes may use: 20% of what is removed, at most 8% of the context."""
    top = max(LOW, min(HIGH, ctx * 8 // 100))
    return max(LOW, min(top, tokens // SHARE))


def pieces(dropped: list, size: int) -> list[str]:
    """Splits the removed messages into pieces. Earlier pieces stay the same as the chat grows."""
    out, current = [], ""
    for m in dropped:
        line = f"{m['role']}: {str(m.get('content') or m.get('tool_calls') or '')[:PER_MESSAGE]}\n"
        if current and len(current) + len(line) > size:
            out.append(current)
            current = ""
        current += line[:size]
    return out + [current] if current else out


def _ask(port: int, system: str, user: str, max_tokens: int) -> str:
    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens, "stream": False, "chat_template_kwargs": {"enable_thinking": False}}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=900) as response:
        return json.loads(response.read())["choices"][0]["message"]["content"] or ""


def make(port: int, prompt: str, ctx: int | None = None):
    ctx = ctx or 8192

    def run(dropped: list) -> str:
        room = budget(sum(len(json.dumps(m)) for m in dropped) // 3, ctx)
        parts, notes = pieces(dropped, max(4000, ctx * 3 // 2)), ""     # about half the context per call
        for part in parts:
            key = hashlib.sha256((prompt + notes + part).encode("utf-8", "replace")).hexdigest()
            if key not in _cache:
                user = f"NOTES SO FAR:\n{notes or '(none)'}\n\nNEXT PART OF THE WORK:\n{part}\n\n" \
                       f"Rewrite the notes to include this part. Use at most {room * 3 // 4} words."
                made = _ask(port, prompt, user, room + 300).strip()
                if not made:
                    raise ValueError("The model returned no notes.")
                _cache[key] = made
                while len(_cache) > 100:
                    _cache.pop(next(iter(_cache)))
            notes = _cache[key]
        return notes

    run.reserve = lambda messages: budget(len(json.dumps(messages)) // 3, ctx)
    return run
