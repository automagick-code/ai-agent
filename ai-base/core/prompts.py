"""System prompt files: one default, plus an optional one per model."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from . import home


def _path(base: Path, key: str) -> Path:
    """key "" = the default prompt. Other keys are quant keys, which are not safe file names."""
    if not key:
        return home.kept(base) / "prompts" / "default.txt"
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", key)[-60:]
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]
    return home.kept(base) / "prompts" / f"{safe}-{digest}.txt"


def read_prompt(base: Path, key: str) -> dict:
    """Returns {text, own, file}. own False means this model is using the default text."""
    path = _path(base, key)
    own = bool(key) and path.is_file()
    source = path if own or not key else _path(base, "")
    text = source.read_text(encoding="utf-8") if source.is_file() else ""
    return {"text": text, "own": own, "file": str(source)}


def save_prompt(base: Path, key: str, text: str) -> None:
    path = _path(base, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def use_default(base: Path, key: str) -> None:
    if key:
        _path(base, key).unlink(missing_ok=True)
