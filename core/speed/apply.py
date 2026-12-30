"""Splits a launch into speed settings and the rest; "Use this" writes the winner into the model's settings; "Back to before" undoes it."""
from __future__ import annotations

import copy

from core import flagcheck, lean
from core.command import split_custom
from core.resolve import clean
from core.command import quoted

# settings that only change speed and memory use, never what the model answers
SPEED = {"--fit", "--fit-target", "--gpu-layers", "--n-cpu-moe", "--cpu-moe", "--n-cpu-ffn", "--moe-cache-mib", "--moe-cache-cpu-share", "--moe-cache-fit",
         "--override-tensor", "--tensor-split", "--split-mode", "--main-gpu", "--batch-size", "--ubatch-size", "--threads", "--threads-batch",
         "--load-mode", "--lazy-mode", "--flash-attn", "--no-kv-offload", "--no-op-offload", "--no-repack", "--prio", "--poll", "--spec-default"}
# belong to every trial, because they change what is loaded or how full the memory is
CARRY = {"--mmproj", "--no-ui", "--log-verbosity", "--ctx-size", "--cache-type-k", "--cache-type-v", "--chat-template", "--chat-template-file",
         "--ple", "--shard", "--override-kv", "--parallel", "--swa-full", "--no-mmproj-offload", "--image-min-tokens", "--image-max-tokens",
         "--rope-scaling", "--rope-scale", "--rope-freq-base", "--rope-freq-scale", "--yarn-orig-ctx", "--jinja", "--no-jinja", "--cache-ram",
         "--ctx-checkpoints", "--kv-unified", "--no-kv-unified"}


def is_speed(flag: str) -> bool:
    return flag in SPEED or flag.startswith("--spec-")


def canonical(specs: dict, flag: str) -> str:
    """-ngl and --n-gpu-layers -> --gpu-layers, -nkvo -> --no-kv-offload: one name per setting."""
    flag = flagcheck._norm(flag)
    names = (specs.get(flag) or {}).get("names") or [flag]
    if flag.startswith("--no-") or flag in SPEED | CARRY:
        return flag
    off = [n for n in names if n.startswith("--no-")]
    if off:                                           # an on/off pair: -n... means the "no" half
        return off[0] if flag.startswith("-n") else flag
    return next((n for n in names if is_speed(n) or n in CARRY), flag)


def split(specs: dict, args: list[str]) -> tuple[list[str], dict]:
    """(what every trial shares, the speed settings as a config). Ports, keys and sampling are left out of both."""
    base, config = [], {}
    for flag, value in flagcheck.pairs(specs, args):
        name = canonical(specs, flag)
        if is_speed(name) and not lean.stays(name, value):
            config[name] = value
        elif is_speed(name):                          # how the file is read belongs to every trial
            base += [name] if value is None else [name, value]
        elif name in CARRY:
            base += [name] if value is None else [name, value]
    return base, config


def without(args: list[str], *flags: str) -> list[str]:
    out, i = [], 0
    while i < len(args):
        if args[i] in flags:
            i += 2
        else:
            out.append(args[i])
            i += 1
    return out


def snapshot(mc, quant: str) -> dict:
    data = mc._data()
    return {b: copy.deepcopy((data.get(b) or {}).get(quant)) for b in ("quants", "custom")}


def restore(mc, quant: str, before: dict) -> None:
    data = mc._data()
    for bucket, value in before.items():
        if value is None:
            (data.get(bucket) or {}).pop(quant, None)
        else:
            data.setdefault(bucket, {})[quant] = value
    mc._save(data)


def fresh(mc, entries: list[dict], specs: dict, quant: str) -> list[str]:
    """How this model is placed and read is chosen by nobody any more, so the memory-saving start counts. Guessing ahead and reading portions stay."""
    return use(mc, entries, specs, quant, {}, None, None, lambda flag, value: flag in lean.PLACE | lean.READS or flag == "--override-tensor")


def use(mc, entries: list[dict], specs: dict, quant: str, config: dict, ctx: int | None, kv: str | None, goes=None) -> list[str]:
    """Writes config as this model's speed settings; every other speed setting of this model goes, but not how the file is read (he set that, 12-29: a test had wiped it). Returns warnings."""
    goes = goes or (lambda flag, value: is_speed(flag) and (flag in config or not lean.stays(flag, value)))
    data, warn = mc._data(), []
    scope = data.setdefault("quants", {}).setdefault(quant, {})
    shared = data.get("app") or {}
    text = (data.get("custom") or {}).get(quant) or ""
    extra: list[str] = []
    for flag, value in flagcheck.pairs(specs, split_custom(text)):
        name = canonical(specs, flag)
        if name not in specs:                          # an older build's word for a speed setting (--mlock) goes too
            if is_speed(flagcheck.RENAMED.get(name, (name,))[0]):
                continue
        if not goes(name, value) and not (name == "--ctx-size" and ctx) and not (name.startswith("--cache-type-") and kv):
            extra += [flag] if value is None else [flag, value]
    left = dict(config)
    for e in entries:
        if not goes(e["flag"], scope.get(e["id"], shared.get(e["id"]))):
            continue
        scope.pop(e["id"], None)
        if e["flag"] in left:
            value = left[e["flag"]]
            try:
                scope[e["id"]] = clean(e, True if value is None else value)
                del left[e["flag"]]
            except ValueError:
                pass                                  # goes into the extra arguments box below
        elif e["id"] in shared:                        # a default for all models would stay in force: switch it off here
            if e["type"] == "switch":
                scope[e["id"]] = False
            else:
                warn.append(f"{e['label']} is also set for all models; remove it there, or it stays in force.")
    for flag, value in left.items():
        extra += [flag] if value is None else [flag, str(value)]
    if ctx:
        scope["ctx_size"] = int(ctx)
    if kv:
        scope["kv_cache_type"] = kv
    everyone = split_custom((data.get("custom") or {}).get("_all") or "")
    for flag, _v in flagcheck.pairs(specs, everyone):
        if is_speed(canonical(specs, flag)):
            warn.append(f"{flag} stands in the extra arguments for all models; remove it there, or it mixes with these settings.")
    if extra:
        data.setdefault("custom", {})[quant] = " ".join(quoted(t) for t in extra)
    else:
        (data.get("custom") or {}).pop(quant, None)
    mc._save(data)
    return warn
