"""Which files did the agent make itself? It may clean those up freely. Kept in config/made.json."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import home

MOST = 5000
_lock = threading.Lock()


def _file(base: Path) -> Path:
    return home.kept(base) / "made.json"


def load(base: Path) -> dict[str, float]:
    try:
        data = json.loads(_file(base).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def note(base: Path, made=(), gone=()) -> None:
    if not made and not gone:
        return
    with _lock:
        data = load(base)
        for path in gone:
            data.pop(str(path), None)
        for path in made:
            data[str(path)] = time.time()
        if len(data) > MOST:
            data = dict(sorted(data.items(), key=lambda x: x[1])[-MOST:])
        file = _file(base)
        file.parent.mkdir(parents=True, exist_ok=True)
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        temp.replace(file)
