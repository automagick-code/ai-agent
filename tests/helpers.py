"""Test helpers: write tiny fake GGUF files and locate the fake llama-server."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

FAKE_LLAMA = Path(__file__).with_name("fake_llama.py")
FAKE_PREFIX = [sys.executable, str(FAKE_LLAMA)]


def _s(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def make_gguf(path: Path, arch: str = "llama", name: str = "test", ctx: int = 4096,
              gguf_type: str | None = None, experts: int | None = None, pad: int = 0) -> Path:
    """Write a small valid GGUF header (plus `pad` zero bytes standing in for weights)."""
    kvs = [("general.architecture", 8, _s(arch))]
    if gguf_type:
        kvs.append(("general.type", 8, _s(gguf_type)))
    kvs.append(("general.name", 8, _s(name)))
    kvs.append((f"{arch}.context_length", 4, struct.pack("<I", ctx)))
    kvs.append((f"{arch}.block_count", 4, struct.pack("<I", 32)))
    # a numeric array that must be skipped over
    kvs.append((f"{arch}.rope.dimension_sections", 9, struct.pack("<IQ", 4, 4) + struct.pack("<4I", 1, 2, 3, 4)))
    if experts:
        kvs.append((f"{arch}.expert_count", 4, struct.pack("<I", experts)))
    # tokenizer data must never be needed
    kvs.append(("tokenizer.ggml.tokens", 9, struct.pack("<IQ", 8, 2) + _s("a") + _s("b")))
    blob = b"GGUF" + struct.pack("<IQQ", 3, 0, len(kvs))
    for key, kind, value in kvs:
        blob += _s(key) + struct.pack("<I", kind) + value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob + b"\0" * pad)
    return path
