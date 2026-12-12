"""Minimal GGUF header reader. Reads only the start of a file, never the weights.

Fails soft: anything unparseable returns None, so a reader problem can never hide a model.
"""
from __future__ import annotations

import struct
import threading
from pathlib import Path
from typing import Any

_SCALARS = {0: ("<B", 1), 1: ("<b", 1), 2: ("<H", 2), 3: ("<h", 2), 4: ("<I", 4), 5: ("<i", 4),
            6: ("<f", 4), 7: ("<?", 1), 10: ("<Q", 8), 11: ("<q", 8), 12: ("<d", 8)}
_KEEP = ("context_length", "block_count", "embedding_length", "expert_count",
         "expert_used_count", "head_count", "head_count_kv")
_MAX_KEYS = 4000


class _Bad(Exception):
    pass


def _read(f: Any, n: int) -> bytes:
    data = f.read(n)
    if len(data) != n:
        raise _Bad("short read")
    return data


def _str(f: Any) -> str:
    (n,) = struct.unpack("<Q", _read(f, 8))
    if n > 1 << 20:
        raise _Bad("string too long")
    return _read(f, n).decode("utf-8", "replace")


def _value(f: Any, kind: int) -> Any:
    if kind in _SCALARS:
        fmt, size = _SCALARS[kind]
        return struct.unpack(fmt, _read(f, size))[0]
    if kind == 8:
        return _str(f)
    if kind == 9:  # arrays are skipped, not returned
        (elem,) = struct.unpack("<I", _read(f, 4))
        (count,) = struct.unpack("<Q", _read(f, 8))
        if count > 5_000_000:
            raise _Bad("array too long")
        if elem in _SCALARS:
            f.seek(count * _SCALARS[elem][1], 1)
        else:
            for _ in range(count):
                _value(f, elem)
        return None
    raise _Bad(f"unknown value type {kind}")


def read_meta(path: str | Path) -> dict[str, Any] | None:
    """Return architecture, type, name, file_type and a few size keys, or None if unreadable."""
    try:
        with open(path, "rb") as f:
            if f.read(4) != b"GGUF":
                return None
            (version,) = struct.unpack("<I", _read(f, 4))
            if version not in (2, 3):
                return None
            _tensors, count = struct.unpack("<QQ", _read(f, 16))
            meta: dict[str, Any] = {k: None for k in ("architecture", "type", "name", "file_type") + _KEEP}
            arch = None
            for _ in range(min(count, _MAX_KEYS)):
                key = _str(f)
                (kind,) = struct.unpack("<I", _read(f, 4))
                value = _value(f, kind)
                if key == "general.architecture":
                    arch = meta["architecture"] = value
                elif key in ("general.type", "general.name", "general.file_type"):
                    meta[key.split(".", 1)[1]] = value
                elif arch and key.startswith(arch + "."):
                    short = key[len(arch) + 1:]
                    if short in _KEEP:
                        meta[short] = value
                elif key.startswith("tokenizer."):
                    break  # everything useful comes before the (huge) tokenizer data
            return meta if meta["architecture"] else None
    except (OSError, _Bad, struct.error, MemoryError):
        return None


_cache: dict[tuple, dict[str, Any] | None] = {}
_cache_lock = threading.Lock()


def read_meta_cached(path: str | Path) -> dict[str, Any] | None:
    """read_meta, remembered until the file's size or timestamp changes."""
    try:
        st = Path(path).stat()
    except OSError:
        return None
    key = (str(path), st.st_size, st.st_mtime_ns)
    with _cache_lock:
        if key in _cache:
            return _cache[key]
    meta = read_meta(path)
    with _cache_lock:
        _cache[key] = meta
    return meta


def has_mtp(path: str | Path) -> bool:
    """True if the model file carries its own MTP draft helper (its layers are named 'nextn').
    Looks through the header only. Unsure counts as no, so a load never fails because of it."""
    try:
        with open(path, "rb") as f:
            head = f.read(48 * 1024 * 1024)
    except OSError:
        return False
    return b".nextn" in head or b"nextn_predict_layers" in head
