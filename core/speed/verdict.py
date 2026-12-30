"""Reads llama-server's log after a trial: why it failed, how the model was placed, and the advice in plain words."""
from __future__ import annotations

import re

from core.fitreport import BUFFER, LAYERS

# texts from llama.cpp b12774: ggml-cuda.cu, ggml-backend.cpp, llama-model.cpp, llama-context.cpp
_FULL = re.compile(r"out of memory|cudaMalloc failed|unable to allocate \S+ buffer|failed to allocate (?:compute \w+ buffers|buffer|\S+ buffer|graph)"
                   r"|failed to allocate compute buffers", re.I)
_RAM = re.compile(r"unable to allocate (?:CPU|CUDA_Host)\S* buffer|failed to allocate (?:CPU|CUDA_Host)\S* buffer", re.I)
_REFUSED = re.compile(r"error: invalid argument: (\S+)|error while handling argument \"([^\"]+)\": ([^\n]*)")
OVERFULL_MIB = 400          # less than this left free: the next browser tab makes the model fail or crawl, so such a setting is not kept


def why_failed(log: str, said: str = "") -> tuple[str, str]:
    """(kind, one plain sentence). kind: refused, ram, oom, slow, crash."""
    m = _REFUSED.search(log)
    if m:
        return "refused", f"this llama-server refused the setting {m[1] or m[2]}" + (f" ({m[3].strip()})" if m[3] else "")
    if _RAM.search(log):
        return "ram", "the main memory was full"
    if _FULL.search(log):
        return "oom", "the video memory was full"
    if said == "too slow":
        return "slow", "it was more than three times slower than plain auto, so it was stopped"
    if "timed out" in said:
        return "slow", "the model did not finish loading in time"
    last = next((x.strip() for x in reversed(log.splitlines()) if re.search(r"error|failed|abort|assert", x, re.I)), "")
    return "crash", "llama-server stopped" + (f" (its log ends with: {last[-160:]})" if last else f" ({said})" if said else "")


def placement(log: str) -> dict:
    """{"layers", "of", "gpu_mib", "ram_mib", "kv_mib", "all_on_gpu"} of the real load (trial fits earlier in the log are left out)."""
    hits = list(LAYERS.finditer(log))
    if not hits:
        return {"all_on_gpu": False}
    sums: dict = {}
    for device, kind, mib in BUFFER.findall(log[hits[-1].start():]):
        on = device.startswith(("CUDA", "Vulkan", "ROCm", "SYCL")) and "Host" not in device
        sums[kind, on] = sums.get((kind, on), 0.0) + float(mib)
    got, of = int(hits[-1][1]), int(hits[-1][2])
    gpu, ram = sums.get(("model", True), 0.0), sums.get(("model", False), 0.0)
    return {"layers": got, "of": of, "gpu_mib": round(gpu), "ram_mib": round(ram), "kv_mib": round(sums.get(("KV", True), 0.0) + sums.get(("KV", False), 0.0)),
            "all_on_gpu": got >= of and gpu > 0 and ram <= 0.08 * (gpu + ram)}       # the word table always stays in main memory


def _k(n: int) -> str:
    return f"{round(n / 1000)}k" if n >= 1000 else str(n)


def advice(facts: dict, outcome: dict) -> list[str]:
    """What this model, chat-memory type and context mean for this card, from what was measured (nothing is estimated from tables)."""
    best = outcome["best_result"]
    if not best.get("ok"):
        return ["No setting worked here, not even plain auto. Try a smaller context, q8_0 chat memory, or a smaller quant of this model."]
    place, ctx, kv = best.get("place") or {}, best.get("ctx") or 0, facts.get("kv") or "f16"
    kind = "mixture-of-experts" if facts.get("moe") else "dense"
    out = []
    if place.get("all_on_gpu"):
        out.append(f"This {kind} model fits fully in video memory at {kv} chat memory with {_k(ctx)} context.")
    elif place.get("gpu_mib"):
        share = place["gpu_mib"] / max(1, place["gpu_mib"] + place["ram_mib"])
        if facts.get("moe"):
            out.append(f"This model is too big for the card at {kv} chat memory with {_k(ctx)} context: only part of the experts stays in video memory "
                       f"({share:.0%} of the model is on the card), the rest runs from main memory. For this kind of model that still works well.")
        else:
            out.append(f"No setting fits this dense model fully in video memory at {kv} chat memory with {_k(ctx)} context: offload to main memory is "
                       f"needed ({share:.0%} is on the card). A smaller quant or context that fits fully would be much faster.")
    elif place.get("ram_mib"):
        out.append("The model runs from main memory only: the graphics card is not used.")
    floor, write = facts.get("floor") or 0, best.get("write") or 0
    if floor and write and not place.get("all_on_gpu"):
        out.append(f"It writes {write:.0f} tokens per second. " + (f"That is over your limit of {floor}, so the overflow into main memory is fine." if write >= floor
                   else f"That is under your limit of {floor} for everyday work, because too much of it lies outside the card. " + ("For planning alone it can still be worth it, when its plans are clearly better: the planning tests tell. Else take" if write >= (facts.get("floor_plan") or 2) else "Also too slow for planning. Take") + " a smaller file of this model, or a smaller context."))
    if best.get("ram") is not None:
        out.append(f"It takes about {best['ram']:.0f} GB of main memory for good. What is only read from the disk is not in that, because Windows can give that room away.")
    free, kv_mib = best.get("free"), place.get("kv_mib") or 0
    if free is not None and kv_mib and ctx and place.get("all_on_gpu"):
        more = int((free - 512) / (kv_mib / ctx))
        if more >= 2000:
            out.append(f"There is room for about {_k(more // 1000 * 1000)} more context.")
    if place.get("all_on_gpu") is False and kv in ("f16", "f32") and kv_mib > 1000:
        out.append(f"The chat memory takes {kv_mib / 1024:.1f} GB. With q8_0 it takes about half, which leaves room for more of the model on the card.")
    if outcome["best"].get("--fit") == "off" and free is not None:
        out.append(f"These settings place the model by hand and leave {free / 1024:.1f} GB of video memory free. If the model later fails to load, another "
                   "program is using the card: close it, or press Back to before.")
    if best.get("overfull") or (outcome["base_result"].get("overfull")):
        out.append("The video memory was almost completely full. Close other programs that use the graphics card, or lower the context.")
    return out
