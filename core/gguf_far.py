"""What of a model on Hugging Face stays in main memory: its table of words (token_embd) is never on the card. Reads only the head of the file there. Muse Glimmer 1.5 (12-28): 12.6 GB to fetch, 9.9 GB on the card; by the size of the file it had been left out."""
from __future__ import annotations

import struct
import urllib.parse

from . import gguf, hf

MOST = 64 * 1024 * 1024                               # so much of the head is read at most
ASIDE = ("token_embd.", "per_layer_token_embd.")
ON_DISK = ("per_layer_token_embd.",)                  # the big table of a model with n-grams (Qwen 4, Agent-Venus): looked up on the disk, a little at a time. Only with mmap, as the app starts such models (lean.py)


class _Stream:
    """The answer of the server, read forwards only."""

    def __init__(self, r) -> None:
        self.r, self.at = r, 0

    def read(self, n: int) -> bytes:
        out = b""
        while len(out) < n and (part := self.r.read(n - len(out))):
            out += part
        self.at += len(out)
        return out

    def seek(self, n: int, _how: int = 1) -> None:
        while n > 0:
            got = len(self.read(min(n, 1 << 20)))
            if not got:
                raise gguf._Bad("short read")
            n -= got


def aside(f, size: int, names: tuple = ASIDE) -> int:
    """Bytes of the file that stay in main memory. f: the head of a GGUF file, size: the whole file. names: how the parts that are meant begin."""
    s = _Stream(f)
    if s.read(4) != b"GGUF":
        raise gguf._Bad("no GGUF")
    version, tensors, count = struct.unpack("<IQQ", gguf._read(s, 20))
    if version not in (2, 3) or tensors > 100_000 or count > gguf._MAX_KEYS:
        raise gguf._Bad("unknown")
    align = 32
    for _ in range(count):
        key = gguf._str(s)
        value = gguf._value(s, struct.unpack("<I", gguf._read(s, 4))[0])
        align = value if key == "general.alignment" and isinstance(value, int) and value > 0 else align
    rows = []
    for _ in range(tensors):
        name = gguf._str(s)
        dims = struct.unpack("<I", gguf._read(s, 4))[0]
        if dims > 8:
            raise gguf._Bad("too many sides")
        gguf._read(s, 8 * dims + 4)
        rows.append((struct.unpack("<Q", gguf._read(s, 8))[0], name))
    rows.sort()
    ends = [at for at, _n in rows[1:]] + [size - (s.at + align - 1) // align * align]
    return sum(max(0, end - at) for (at, name), end in zip(rows, ends) if name.startswith(names))


def on_disk(repo: str, quant: dict) -> int:
    """Bytes of the table that is looked up on the disk, in whichever of its files it lies."""
    return sum(_of(repo, file["name"], file["size"], ON_DISK) for file in (quant.get("files") or [])[:6])


def of(repo: str, quant: dict) -> int:
    """0 = it could not be read, or the model is in several files."""
    return _of(repo, quant["files"][0]["name"], quant["size"]) if len(quant.get("files") or []) == 1 else 0


def _of(repo: str, name: str, size: int, names: tuple = ASIDE) -> int:
    try:
        r = hf._open(f"{hf.BASE}/{hf._check(repo)}/resolve/main/{urllib.parse.quote(name)}", {"Range": f"bytes=0-{MOST - 1}"})
    except ValueError as exc:
        if "did not answer" in str(exc):              # not "nothing stays aside": nobody knows
            raise
        return 0
    try:
        with r:
            return aside(r, size, names)
    except (ConnectionError, TimeoutError) as exc:
        raise ValueError(f"Hugging Face did not answer: {exc}") from exc
    except (ValueError, OSError, KeyError, struct.error, gguf._Bad):
        return 0
