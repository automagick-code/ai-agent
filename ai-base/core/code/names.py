"""Small shared question about file names."""
from __future__ import annotations


def is_test(file: str) -> bool:
    parts = file.lower().split("/")
    return any(p in ("test", "tests", "__tests__") for p in parts[:-1]) or parts[-1].startswith("test_") or ".test." in parts[-1]
