"""Per-quant settings stored as JSON: app-level defaults, per-quant overrides, custom text."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from . import paths
from .resolve import clean, resolve as _resolve
from .store import JsonStore


_STORE_PATH = Path("config") / "model_settings.json"
_DEFAULTS: dict[str, Any] = {"app": {}, "quants": {}, "custom": {}}


class ModelConfig:
    """Thin wrapper around a JsonStore for model settings."""

    def __init__(self, store_path: Path | None = None) -> None:
        self._store = JsonStore(store_path or paths.BASE / _STORE_PATH, _DEFAULTS)

    # --- persistence helpers ---

    def _data(self) -> dict[str, Any]:
        """Load the full data dict (thread-safe)."""
        return self._store.load()

    def _save(self, data: dict[str, Any]) -> None:
        """Save atomically."""
        self._store.save(data)

    # --- layers for resolve.resolve(...) ---

    def layers(self, quant_key: str) -> list[tuple[str, dict]]:
        """Return [(name, values), ...] in priority order: app first, then this quant."""
        data = self._data()
        out: list[tuple[str, dict]] = [("app default", dict(data.get("app", {})))]
        qdata = data.get("quants", {}).get(quant_key)
        if qdata:
            out.append((f"model {quant_key}", qdata))
        return out

    # --- individual value access ---

    def get_value(self, scope: str, id_: str) -> Any | None:
        """Return the raw stored value for (scope, id), or None."""
        data = self._data()
        bucket = data.get(scope, {})
        if isinstance(bucket, dict):
            return bucket.get(id_)
        return None

    def set_value(self, scope: str, id_: str, value: Any,
                  catalog_entries: list[dict] | None = None) -> None:
        """Validate with resolve.clean (if catalog given), then persist.

        Raises ValueError if the value does not match the catalog entry's type/range.
        """
        if catalog_entries is not None:
            by_id = {e["id"]: e for e in catalog_entries}
            if id_ in by_id:
                clean(by_id[id_], value)  # raises ValueError on bad value

        data = self._data()
        bucket = data.setdefault(scope, {})
        if not isinstance(bucket, dict):
            bucket = {}
            data[scope] = bucket
        bucket[id_] = value
        self._save(data)

    def clear_value(self, scope: str, id_: str) -> None:
        """Delete the key entirely (never save empty string)."""
        data = self._data()
        bucket = data.get(scope)
        if isinstance(bucket, dict) and id_ in bucket:
            del bucket[id_]
            self._save(data)


# Module-level singleton so web/api.py can import it directly.
_model_config: ModelConfig | None = None


def get_config(store_path: Path | None = None) -> ModelConfig:
    """Return the singleton ModelConfig, creating it if needed."""
    global _model_config
    if _model_config is None:
        _model_config = ModelConfig(store_path)
    return _model_config

# Public alias for direct import.
model_config = get_config()


def reset_config_for_test() -> None:
    """Remove the singleton (for tests that need a fresh store)."""
    global _config
    _config = None
    # Clean the default store file if it exists, to avoid stale data between tests
    try:
        from pathlib import Path
        path = Path("config/model_settings.json")
        if path.exists():
            path.write_text("{}\n")
    except Exception:
        pass
