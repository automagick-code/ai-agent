"""Tiny JSON file store. A corrupt file is set aside as .bad; it never crashes the app."""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any


class JsonStore:
    def __init__(self, path: str | Path, defaults: dict[str, Any] | None = None) -> None:
        self.path = Path(path)
        self.defaults = dict(defaults or {})
        self._lock = threading.RLock()

    def load(self) -> dict[str, Any]:
        """Saved values layered over the defaults."""
        data = copy.deepcopy(self.defaults)   # a copy of the nested dicts too, so stores never share state
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                data.update(saved)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            try:
                os.replace(self.path, self.path.with_suffix(".bad"))
            except OSError:
                pass
        return data

    def save(self, data: dict[str, Any]) -> None:
        """Write atomically (temp file, then rename)."""
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)

    def update(self, **changes: Any) -> dict[str, Any]:
        """Load, apply changes, save, return the new values."""
        with self._lock:
            data = self.load()
            data.update(changes)
            self.save(data)
            return data

    def change(self, work) -> dict[str, Any]:
        """work(the values now) -> {name: new value}, in one go: two clicks at the same moment must not undo each other."""
        with self._lock:
            return self.update(**work(self.load()))
