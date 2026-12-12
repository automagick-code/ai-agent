"""Reads llama-server's log: how much of the model went to the graphics card."""
from __future__ import annotations

import re
from pathlib import Path

LAYERS = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")
BUFFER = re.compile(r"(\S+)\s+(model|KV|compute) buffer size\s*=\s*([\d.]+) MiB")


def report(log: Path) -> str:
    """'GPU layers 41/41 · weights 7.1 GB on GPU, 15.0 GB in RAM · chat memory 1.2 GB on GPU', or ''."""
    try:
        text = Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    sizes: dict[tuple[str, bool], float] = {}
    for device, kind, mib in BUFFER.findall(text):
        gpu = device.startswith(("CUDA", "Vulkan", "ROCm", "Metal", "SYCL")) and "Host" not in device
        sizes[(kind, gpu)] = sizes.get((kind, gpu), 0) + float(mib) / 1024
    parts = []
    layers = LAYERS.findall(text)
    cpu_only = ("model", False) in sizes and not sizes.get(("model", True))
    if cpu_only:
        return f"⚠ RUNNING ON CPU ONLY (graphics card not used, this will be slow) · weights {sizes[('model', False)]:.1f} GB in RAM"
    if layers:
        parts.append(f"GPU layers {layers[-1][0]}/{layers[-1][1]}")
    if ("model", True) in sizes or ("model", False) in sizes:
        parts.append(f"weights {sizes.get(('model', True), 0):.1f} GB on GPU, {sizes.get(('model', False), 0):.1f} GB in RAM")
    if ("KV", True) in sizes:
        parts.append(f"chat memory {sizes[('KV', True)]:.1f} GB on GPU")
    return " · ".join(parts)


# known load failures, in plain words
HINTS = [("doesn't contain MTP layers", "This model file has no MTP helper. In Model Settings set Speculative type "
          "to ngram-mod (or none) and load again.")]


def explain(log_tail: str, message: str) -> str:
    return next((text for sign, text in HINTS if sign in log_tail), message)
