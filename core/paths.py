"""Where things live: all of it in the app's own folder, the one with main.py."""
from __future__ import annotations

import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def default_models_dir(base: Path = BASE) -> Path:
    return Path(base) / "Models"


def default_server_path(base: Path = BASE) -> str:
    """Best guess for llama-server. Returns '' when nothing is found."""
    names = ("llama-server.exe", "llama-server")
    for folder in (Path(base) / "runtime" / "llama.cpp", Path(base) / "runtime"):
        for name in names:
            if (folder / name).is_file():
                return str((folder / name).resolve())
    return next((hit for name in names if (hit := shutil.which(name))), "")
