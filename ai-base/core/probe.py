"""Asks a llama-server whether it accepts '--moe-cache-mib auto' (Unsloth's build does)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

_cache: dict[str, bool] = {}


def accepts_auto(exe: str) -> bool:
    if not exe or not Path(exe).is_file():
        return False
    if exe not in _cache:
        try:      # the value is read before --version exits, so a server without it returns an error
            done = subprocess.run([exe, "--moe-cache-mib", "auto", "--version"], capture_output=True, timeout=60,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
            _cache[exe] = done.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _cache[exe] = False
    return _cache[exe]


def find_unsloth(root: Path | None = None) -> str:
    """The newest llama-server under ~/.unsloth that accepts 'auto', or ''."""
    root = root or Path.home() / ".unsloth"
    name = "llama-server.exe" if os.name == "nt" else "llama-server"
    found = sorted((p for p in root.rglob(name) if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    return next((str(p) for p in found if accepts_auto(str(p))), "")
