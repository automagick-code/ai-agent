"""Tests for GGUF profile discovery, caching, and invalidation."""

from __future__ import annotations

from pathlib import Path
import json
import struct
import tempfile
import unittest
from unittest.mock import patch

from model_profiles import ModelProfileStore
from resource_report import read_gguf_profile


def _string(value: str) -> bytes:
    raw = value.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def _write_tiny_gguf(path: Path) -> None:
    metadata = b"".join([
        _string("general.architecture") + struct.pack("<I", 8) + _string("qwen2"),
        _string("general.name") + struct.pack("<I", 8) + _string("Tiny test model"),
        _string("qwen2.context_length") + struct.pack("<IQ", 10, 32768),
    ])
    tensors = _string("blk.0.attn.weight") + struct.pack("<IQIQ", 1, 64, 12, 0)
    path.write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 1, 3) + metadata + tensors)


class ModelProfileStoreTests(unittest.TestCase):
    def test_first_discovery_reads_metadata_then_reuses_persistent_cache(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "tiny.gguf"
            cache = root / "config" / "model_profiles.json"
            _write_tiny_gguf(model)

            with patch("model_profiles.read_gguf_profile", wraps=read_gguf_profile) as read:
                store = ModelProfileStore(cache)
                first = store.discover([model])
                second = store.discover([model])
                reloaded = ModelProfileStore(cache).discover([model])

            self.assertEqual(read.call_count, 1)
            self.assertEqual(first[0]["profile_summary"]["architecture"], "qwen2")
            self.assertEqual(first[0]["profile_summary"]["context_length"], 32768)
            self.assertEqual(first, second)
            self.assertEqual(second, reloaded)
            self.assertEqual(json.loads(cache.read_text(encoding="utf-8"))["schema_version"], 1)

    def test_changed_file_identity_rebuilds_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "tiny.gguf"
            _write_tiny_gguf(model)
            store = ModelProfileStore(root / "profiles.json")
            store.discover([model])
            with patch("model_profiles.read_gguf_profile", wraps=read_gguf_profile) as read:
                with model.open("ab") as file:
                    file.write(b"changed")
                store.discover([model])
            self.assertEqual(read.call_count, 1)


if __name__ == "__main__":
    unittest.main()
