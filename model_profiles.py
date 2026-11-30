"""Persistent, lightweight profiles for locally discovered GGUF models."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from resource_report import ReportError, read_gguf_profile


CACHE_SCHEMA_VERSION = 1
PROFILE_PARSER_VERSION = "builtin-gguf-reader-v1"


class ModelProfileStore:
    """Cache GGUF header metadata by path, file size, mtime, and parser version.

    GGUF tensor payloads are never read. The cache is machine-local, written
    atomically, and may be rebuilt at any time from the model files.
    """

    def __init__(self, cache_path: str | Path):
        self.cache_path = Path(cache_path)
        self._lock = threading.RLock()
        self._profiles: dict[str, dict[str, Any]] = {}
        self._load_cache()

    def _load_cache(self) -> None:
        try:
            document = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if document.get("schema_version") != CACHE_SCHEMA_VERSION:
                return
            profiles = document.get("profiles", {})
            if isinstance(profiles, dict):
                self._profiles = {str(key): value for key, value in profiles.items() if isinstance(value, dict)}
        except (OSError, json.JSONDecodeError, AttributeError):
            self._profiles = {}

    def _save_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.cache_path.with_suffix(self.cache_path.suffix + ".tmp")
        document = {"schema_version": CACHE_SCHEMA_VERSION, "profiles": self._profiles}
        temporary_path.write_text(json.dumps(document, indent=2), encoding="utf-8")
        temporary_path.replace(self.cache_path)

    @staticmethod
    def _key(path: Path) -> str:
        return str(path.resolve()).casefold()

    @staticmethod
    def _identity(path: Path) -> dict[str, Any]:
        stat = path.stat()
        return {
            "path": str(path.resolve()),
            "size_bytes": stat.st_size,
            "modified_ns": stat.st_mtime_ns,
            "parser_version": PROFILE_PARSER_VERSION,
        }

    @staticmethod
    def _summary(profile: dict[str, Any]) -> dict[str, Any]:
        metadata = profile.get("metadata_fields", {})
        architecture = metadata.get("general.architecture")
        context_length = metadata.get("general.context_length")
        if context_length is None and architecture:
            context_length = metadata.get(f"{architecture}.context_length")
        return {
            "available": True,
            "status": "ready",
            "model_name": metadata.get("general.name"),
            "architecture": architecture,
            "context_length": context_length,
            "file_type": metadata.get("general.file_type"),
            "tensor_count": profile.get("tensor_count"),
            "block_layer_count": profile.get("block_layer_count"),
            "metadata_key_count": len(profile.get("metadata_index", [])),
            "parser_version": PROFILE_PARSER_VERSION,
        }

    def discover(self, paths: list[Path]) -> list[dict[str, Any]]:
        """Ensure every discovered GGUF has a current profile and return rows."""
        rows: list[dict[str, Any]] = []
        dirty = False
        with self._lock:
            for path in paths:
                if "mmproj" in path.name:
                    # Multimodal projectors (unsloth's): mmproj-F16.gguf,
                    # mmproj-Ornith-1.5-9B-BF16.gguf, ... They pair with a model;
                    # keep them on disk but don't list them as models. Drop any
                    # stale cached entry so they never accumulate.
                    self._profiles.pop(self._key(path), None)
                    dirty = True
                    continue
                try:
                    identity = self._identity(path)
                except OSError:
                    continue
                key = self._key(path)
                cached = self._profiles.get(key)
                if cached and cached.get("identity") == identity:
                    entry = cached
                else:
                    try:
                        profile = read_gguf_profile(path)
                        entry = {"identity": identity, "status": "ready", "profile": profile}
                    except (OSError, ReportError, ValueError) as exc:
                        entry = {"identity": identity, "status": "unavailable", "error": str(exc)}
                    self._profiles[key] = entry
                    dirty = True
                summary = self._summary(entry["profile"]) if entry.get("status") == "ready" else {
                    "available": False,
                    "status": "unavailable",
                    "error": entry.get("error", "GGUF metadata could not be read."),
                    "parser_version": PROFILE_PARSER_VERSION,
                }
                rows.append({
                    "name": path.name,
                    "size_gb": round(identity["size_bytes"] / (1024**3), 2),
                    "profile_summary": summary,
                })
            cache_saved = True
            if dirty:
                try:
                    self._save_cache()
                except OSError:
                    cache_saved = False
            for row in rows:
                row["profile_summary"]["cache_saved"] = cache_saved
        return rows

    def get(self, path: str | Path) -> dict[str, Any] | None:
        """Return one current cached profile, scanning it if necessary."""
        model_path = Path(path).expanduser()
        self.discover([model_path])
        with self._lock:
            entry = self._profiles.get(self._key(model_path))
            if not entry:
                return None
            return dict(entry)
