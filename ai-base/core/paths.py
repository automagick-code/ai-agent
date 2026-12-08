"""Where things live. Everything is found relative to the base folder (the one holding main.py).

The base folder can sit inside the old project (ai-agent/ai-base) or stand alone: Models and
runtime are looked for beside the base folder first, then inside it.
"""
from __future__ import annotations

import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def default_models_dir(base: Path = BASE) -> Path:
    for candidate in (base.parent / "Models", base / "Models"):
        if candidate.is_dir():
            return candidate
    return base / "Models"


def default_server_path(base: Path = BASE) -> str:
    """Best guess for llama-server. Returns '' when nothing is found."""
    names = ("llama-server.exe", "llama-server")
    folders = [
        base.parent / "runtime" / "llama.cpp", base / "runtime" / "llama.cpp",
        base.parent / "runtime", base / "runtime",
    ]
    for folder in folders:
        for name in names:
            if (folder / name).is_file():
                return str((folder / name).resolve())
    for name in names:
        hit = shutil.which(name)
        if hit:
            return hit
    return ""
