"""Asks the loaded model to boil old messages down to notes (uses the 'Compressor' role)."""
from __future__ import annotations

import json
import urllib.request

_cache: dict[int, str] = {}


def make(port: int, prompt: str):
    def run(dropped: list) -> str:
        text = "\n".join(f"{m['role']}: {str(m.get('content') or m.get('tool_calls') or '')[:1500]}" for m in dropped)[-24000:]
        key = hash(text)
        if key not in _cache:
            body = {"messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
                    "max_tokens": 700, "stream": False}
            request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(request, timeout=300) as response:
                _cache[key] = json.loads(response.read())["choices"][0]["message"]["content"] or ""
            if len(_cache) > 20:
                _cache.pop(next(iter(_cache)))
        return _cache[key]
    return run
