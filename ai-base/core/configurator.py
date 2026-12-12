"""Turns ideas for settings into a checked list. Taste settings (reasoning, context size, sampling,
GPU target...) are never suggested, and nothing that is already the default is suggested."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import gpu
from .resolve import clean

CATALOG_HELP = Path(__file__).resolve().parent.parent / "catalog" / "llama-help.txt"
# only speed and memory settings may come from a web page: nothing that opens access or writes files
SAFE_IDS = {"batch_size", "ubatch_size", "kv_cache_type", "cache_prompt", "fit", "gpu_layers", "tensor_split",
            "moe_cache_mib", "cpu_moe", "moe_cache_cpu_share", "load_mode", "lazy_mode", "override_tensor",
            "spec_default", "spec_type", "spec_draft_model", "spec_draft_ngl", "spec_draft_n_max",
            "spec_draft_n_min", "spec_ngram_mod_n_min", "spec_ngram_mod_n_max"}
SAFE_EXTRA = {"--flash-attn", "--ple", "--n-cpu-moe", "--mlock", "--threads", "--swa-full", "--cache-ram",
              "--ctx-checkpoints", "--spec-draft-p-min", "--image-min-tokens", "--image-max-tokens",
              "--no-mmproj-offload", "--no-warmup", "--context-shift", "--no-context-shift"}
FILE_FLAGS = {"--spec-draft-model", "-md", "--model-draft", "--ple"}     # value must be a file on this PC


def ram_gb() -> float:
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):      # MEMORYSTATUSEX: two 32-bit and seven 64-bit numbers
                _fields_ = [("l", ctypes.c_uint32), ("load", ctypes.c_uint32), ("total", ctypes.c_uint64)] + \
                           [(f"x{i}", ctypes.c_uint64) for i in range(6)]
            s = Status()
            s.l = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
            return s.total / 1024 ** 3
        with open("/proc/meminfo") as f:
            return int(f.readline().split()[1]) / 1024 ** 2
    except (OSError, ValueError, AttributeError):
        return 0.0


def facts(model: dict, quant: dict) -> dict:
    info = model.get("info") or {}
    return {"vram_gb": round(gpu.total_mib() / 1024, 1), "ram_gb": round(ram_gb()), "model_gb": quant.get("size_gb"),
            "arch": info.get("architecture"), "moe": bool(info.get("moe")), "max_ctx": info.get("context_length")}


def known_flags() -> set[str]:
    """Every flag your llama-server lists."""
    text = CATALOG_HELP.read_text(encoding="utf-8", errors="replace")
    heads = [line.split("  ")[0] + " " + line[:40] for line in text.splitlines() if line.startswith("-")]
    return set(re.findall(r"(?<![\w-])--?[A-Za-z][\w-]*", " ".join(heads)))


def hardware(f: dict, entries: list[dict]) -> list[dict]:
    if (f["model_gb"] or 0) <= f["vram_gb"] * 0.55 and (f["max_ctx"] or 0) < 65536:
        return []
    return [{"flag": "--cache-type-k", "value": "q8_0", "source": "Your hardware",
             "why": f"Halves the memory the conversation takes with almost no quality loss "
                    f"(model {f['model_gb']} GB, card {f['vram_gb']} GB)."}]


def check(ideas: list[dict], entries: list[dict], files: list[str], saved: dict, custom: list[str]) -> tuple[list, list]:
    """ideas = [{flag, value, why, source, tick?}]. Returns (proposals for the screen, rejected)."""
    by = {}
    for e in entries:
        for flag in [e["flag"], e.get("off_flag"), *e.get("aliases", []), *e.get("also", [])]:
            if flag:
                by[flag] = e
    listed, good, bad, seen = known_flags(), [], [], set()
    for idea in ideas:
        flag, value = str(idea.get("flag", "")).strip(), str(idea.get("value") if idea.get("value") is not None else "").strip()
        entry = by.get(flag)
        def reject(why):
            bad.append(f"{flag} {value}".strip() + f": {why}")
        if not (entry and entry["id"] in SAFE_IDS) and flag not in SAFE_EXTRA:
            if flag.startswith("-") and not entry:
                reject("not a speed or memory setting" if flag in listed else "your llama-server does not list it")
            continue
        if flag in FILE_FLAGS:
            name = value.replace("\\", "/").rsplit("/", 1)[-1].lower()
            match = [p for p in files if Path(p.replace("\\", "/")).name.lower() == name]
            if not match:
                reject("that file is not downloaded")
                continue
            value = match[0]
        elif any(c in value for c in "\"'\n") or value.startswith("--") or len(value) > 200:
            reject("odd value")
            continue
        item = {"why": str(idea.get("why", ""))[:300], "source": idea.get("source", ""), "tick": idea.get("tick", True)}
        if entry:
            if entry["type"] in ("switch", "bool"):
                value = flag != entry.get("off_flag") and value.lower() not in ("off", "false", "0")
            try:
                value = clean(entry, value)
            except ValueError as exc:
                reject(str(exc))
                continue
            text = ("on" if value else "off") if isinstance(value, bool) else str(value)
            default = str(entry.get("default_text", "")).split(" ")[0].lower()
            current = saved.get(entry["id"])
            if current == value or (current is None and text.lower() == default):
                continue
            item.update(key=entry["id"], label=entry["label"], value=value, shown=text, kind="setting")
        else:
            if flag not in listed:
                reject("your llama-server does not list it")
                continue
            current = None
            if flag in custom:
                i = custom.index(flag)
                current = custom[i + 1] if i + 1 < len(custom) and not custom[i + 1].startswith("-") else ""
                if current == value:
                    continue
            item.update(key=flag, label=flag, value=value, shown=value or "on", kind="custom")
        if item["key"] in seen:
            continue
        seen.add(item["key"])
        if current is not None:
            item.update(tick=False, why=f"You have {current}. Tick to replace it. " + item["why"])
        good.append(item)
    return good, bad
