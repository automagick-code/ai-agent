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
            "spec_draft_n_min", "spec_ngram_mod_n_min", "spec_ngram_mod_n_max",
            "temp", "top_k", "top_p", "min_p", "presence_penalty"}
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


def moe(f: dict, auto: bool) -> list[dict]:
    """A mixture-of-experts model too big for the card: experts in RAM, spare VRAM caches the busy ones."""
    if not f["moe"] or (f["model_gb"] or 0) <= f["vram_gb"] * 0.85:
        return []
    out = [{"flag": "--cpu-moe", "value": "on", "source": "Mixture-of-experts",
            "why": "Keeps the big expert layers in RAM so the rest fits on the graphics card."}]
    if auto:
        out.append({"flag": "--moe-cache-mib", "value": "auto", "source": "Mixture-of-experts",
                    "why": "What Unsloth does: leftover video memory holds the most used experts."})
    return out


def tidy(ideas: list[dict]) -> list[dict]:
    """Removes quotes around values, joins several -ot rules into one, and drops -ot expert rules
    when --cpu-moe already does the same."""
    out, rules, first = [], [], None
    cpu_moe = any(i.get("flag") in ("--cpu-moe", "-cmoe") for i in ideas)
    for idea in ideas:
        value = str(idea.get("value") if idea.get("value") is not None else "").strip().strip("\"'`").strip()
        idea = dict(idea, value=value.replace('"', "").replace("'", ""))
        if idea.get("flag") not in ("--override-tensor", "-ot"):
            out.append(idea)
            continue
        first = first or idea
        for rule in idea["value"].split(","):
            if rule and rule not in rules and not (cpu_moe and "exps" in rule):
                rules.append(rule)
    if rules:
        out.append(dict(first, flag="--override-tensor", value=",".join(rules)))
    return out


def typed_values(custom: list[str], by: dict, saved: dict) -> tuple[dict, set]:
    """What is already in force. The extra arguments box wins over saved settings.
    Returns (values by setting id, ids that came from the box)."""
    now, boxed = dict(saved), set()
    for i, part in enumerate(custom):
        flag, _, value = part.partition("=") if part.startswith("--") and "=" in part.split(".")[0] else (part, "", "")
        if not value and i + 1 < len(custom) and not custom[i + 1].startswith("-"):
            value = custom[i + 1]
        if flag in ("--override-tensor", "-ot") and "exps" in value:
            now["cpu_moe"] = True            # does the same job as --cpu-moe
            boxed.add("cpu_moe")
        entry = by.get(flag)
        if not entry:
            continue
        try:
            now[entry["id"]] = clean(entry, flag != entry.get("off_flag") if entry["type"] in ("switch", "bool") else value)
        except ValueError:
            now[entry["id"]] = value
        boxed.add(entry["id"])
    return now, boxed


def check(ideas: list[dict], entries: list[dict], files: list[str], saved: dict, custom: list[str]) -> tuple[list, list]:
    """ideas = [{flag, value, why, source, tick?}]. Returns (proposals for the screen, rejected)."""
    by = {}
    for e in entries:
        for flag in [e["flag"], e.get("off_flag"), *e.get("aliases", []), *e.get("also", [])]:
            if flag:
                by[flag] = e
    listed, good, bad, seen = known_flags(), [], [], set()
    saved, boxed = typed_values(custom, by, saved)
    if saved.get("cpu_moe"):                       # experts are already on the CPU
        ideas = tidy([{"flag": "--cpu-moe", "value": "on"}] + ideas)[1:]
    for idea in tidy(ideas):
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
            where = " in the extra arguments box, which wins: remove it there first" if item["key"] in boxed else ""
            item.update(tick=False, why=f"You have {current}{where}. " + item["why"])
        good.append(item)
    return good, bad


def fix_for_file(ideas: list[dict], files: list[str], mtp_inside: bool) -> tuple[list[dict], bool]:
    """Drops draft-mtp when neither the model file nor a downloaded mtp- file can provide it."""
    helper = any(Path(p.replace("\\", "/")).name.lower().startswith("mtp-") for p in files)
    wants = any(i.get("flag") == "--spec-type" and "draft-mtp" in str(i.get("value")) for i in ideas)
    if mtp_inside or helper or not wants:
        return ideas, False
    return [i for i in ideas if i.get("flag") not in ("--spec-type", "--spec-draft-n-max", "--spec-draft-n-min")], True


def moe_loading(ideas: list[dict]) -> list[dict]:
    """llama.cpp asks for this when experts stay in RAM, unless the guide needs another load mode."""
    if any(i.get("flag") in ("--load-mode", "--lazy-mode") or "per_layer" in str(i.get("value")) for i in ideas):
        return []
    return [{"flag": "--load-mode", "value": "none", "source": "Mixture-of-experts",
             "why": "llama.cpp recommends this when experts are kept in RAM (faster replies, slower loading)."}]
