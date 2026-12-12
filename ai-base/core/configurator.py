"""Suggests settings that make a model run well on THIS computer. Taste settings (reasoning, context size,
GPU target, API prefix...) are never suggested: those stay yours."""
from __future__ import annotations

import os
import shlex

from . import gpu, unsloth

# user preferences: never imported or suggested
PREFERENCE = {"--reasoning", "--reasoning-budget", "--reasoning-format", "--ctx-size", "-c", "--fit-target", "--fit-ctx",
              "--api-prefix", "--chat-template-kwargs", "--chat-template-file", "--chat-template", "--metrics",
              "--slot-save-path", "--host", "--alias", "--temp", "--top-k", "--top-p", "--min-p", "--repeat-penalty"}


def ram_gb() -> float:
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong)] + \
                           [(f"x{i}", ctypes.c_ulonglong) for i in range(5)]
            s = Status()
            s.l = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
            return s.total / 1024 ** 3
        with open("/proc/meminfo") as f:
            return int(f.readline().split()[1]) / 1024 ** 2
    except (OSError, ValueError, AttributeError):
        return 32.0


def facts(model: dict, quant: dict) -> dict:
    info = model.get("info") or {}
    return {"vram_gb": round(gpu.total_mib() / 1024, 1), "ram_gb": round(ram_gb()), "model_gb": quant.get("size_gb"),
            "arch": info.get("architecture"), "moe": bool(info.get("moe")), "max_ctx": info.get("context_length")}


def suggest(model: dict, quant: dict, entries: list[dict], tokens: list[str] | None, f: dict | None = None) -> dict:
    """Returns {facts, proposals: [{key, label, value, why, source, kind}]}. kind 'setting' or 'custom'."""
    f = f or facts(model, quant)
    ids = {e["id"] for e in entries}
    props: list[dict] = []

    def setting(id_, label, value, why, source="Your hardware"):
        if id_ in ids:
            props.append({"key": id_, "label": label, "value": value, "why": why, "source": source, "kind": "setting"})

    props.append({"key": "--flash-attn", "label": "Flash attention", "value": "on", "kind": "custom", "source": "Your hardware",
                  "why": "Faster and uses less memory on an NVIDIA card. Almost every Unsloth launch uses it."})
    setting("fit", "Auto-fit to memory", "on", "Lets llama.cpp choose how much goes on the GPU, so it does not run out of memory.")
    big = (f["model_gb"] or 0) > f["vram_gb"] * 0.55
    if big or (f["max_ctx"] or 0) >= 65536:
        setting("kv_cache_type", "KV cache type", "q8_0", f"Halves the memory the conversation takes with almost no quality loss "
                f"(model {f['model_gb']} GB on a {f['vram_gb']} GB card).")
    if tokens:
        data = unsloth.to_settings([t for i, t in enumerate(tokens)], entries, gpu.total_mib())
        skip = set()
        for id_, label, value in data["applied"]:
            entry = next(e for e in entries if e["id"] == id_)
            if entry["flag"] in PREFERENCE or any(a in PREFERENCE for a in entry.get("aliases", [])):
                skip.add(id_)
                continue
            if not any(p["key"] == id_ for p in props):
                setting(id_, label, value, "Unsloth used this for this model.", "Unsloth's last launch")
        parts = shlex.split(data["custom"]) if data["custom"] else []
        i = 0
        while i < len(parts):
            flag, value = parts[i], None
            i += 1
            if i < len(parts) and not parts[i].startswith("-"):
                value, i = parts[i], i + 1
            if flag in PREFERENCE or any(p["key"] == flag for p in props):
                continue
            props.append({"key": flag, "label": flag, "value": value or "", "kind": "custom", "source": "Unsloth's last launch",
                          "why": "Unsloth used this for this model (not in the settings list yet)."})
    return {"facts": f, "proposals": props}
