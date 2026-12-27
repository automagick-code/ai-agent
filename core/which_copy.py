"""TWO COPIES of the app (his go, 12-26 20:06): the one he uses, and the WORKSHOP, where Claude, the tests and his local model build. config/copy.json makes a copy the workshop; without it, it is his."""
from __future__ import annotations

import json
from pathlib import Path

NAME = "Symphony"
YOURS, WORKSHOP = 8765, 8766                          # the address of each: 127.0.0.1:...


def _told(base) -> dict:
    try:
        data = json.loads((Path(base) / "config" / "copy.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def workshop(base) -> bool:
    return _told(base).get("workshop") is True


def port(base) -> int:
    return WORKSHOP if workshop(base) else YOURS


def proxy_port(base) -> int:
    """The fixed address of the model for other programs."""
    return 8138 if workshop(base) else 8137


def title(base) -> str:
    return NAME + (" workshop" if workshop(base) else "")


def version(base) -> dict:
    """{"version": "0.1.0", "news": [...]} of this copy."""
    try:
        return json.loads((Path(base) / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": "0.0.0", "news": []}
