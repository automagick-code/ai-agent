"""Total video memory in MiB (NVIDIA only; 12 GB is assumed if it cannot be read)."""
from __future__ import annotations

import subprocess

_cached: list[int] = []


def total_mib() -> int:
    if not _cached:
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=10,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            _cached.append(max(int(x) for x in out.split()))
        except (OSError, ValueError, subprocess.SubprocessError):
            _cached.append(12288)
    return _cached[0]
