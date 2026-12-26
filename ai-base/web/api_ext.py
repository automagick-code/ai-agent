"""What the extension in his browser calls (ai-base/extension/worker.js): it asks for an order, and it brings the answer. Its key is another one than the page's, and opens nothing else."""
from __future__ import annotations

import logging
import secrets

from core import bridge


def ready(app, port: int) -> None:
    try:
        bridge.prepare(app.base, port)
    except OSError as exc:                            # the app works without it
        logging.getLogger("web").warning("the extension's key was not written: %s", exc)


def allowed(app, key, origin) -> bool:
    """Only an extension (a website always sends its own address as the origin), and only with the key of this PC."""
    return str(origin or "").startswith("chrome-extension://") and secrets.compare_digest(str(key or "").encode(), bridge.key(app.base).encode())


def route(app, path: str, body: dict) -> dict:
    if path == "/ext/poll":
        return bridge.poll(app.base, body.get("browser") or "", body.get("version") or "")
    if path == "/ext/answer":
        bridge.answer(str(body.get("id") or ""), body)
        return {"ok": True}
    raise ValueError("Not found.")
