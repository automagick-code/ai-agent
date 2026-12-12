"""How full the context is, from llama-server's replies."""
from __future__ import annotations

import json
import urllib.request


def event(data: dict) -> dict | None:
    usage, timings = data.get("usage") or {}, data.get("timings") or {}
    used = usage.get("total_tokens") or sum(timings.get(k) or 0 for k in ("cache_n", "prompt_n", "predicted_n"))
    if not used:
        return None
    return {"type": "usage", "used": used, "ctx": None, "tps": timings.get("predicted_per_second")}


def context_size(port: int) -> int | None:
    """The size the server really loaded (it can differ from what was asked for)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/props", timeout=5) as response:
            return int(json.loads(response.read())["default_generation_settings"]["n_ctx"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
