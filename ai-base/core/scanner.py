"""Find models. One entry per model, with every quant listed under it.

Handles: Hugging Face cache layout (models--org--name/snapshots/<hash>/file.gguf), loose files,
folder/folder/model layouts, split models (-00001-of-0000N) and mmproj (vision) files.
Fails open: a file whose header cannot be read is still listed, with a warning.

Try it:  python -m core.scanner "C:\\path\\to\\Models"
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from . import gguf

SKIP_DIRS = {"blobs", ".locks", ".cache", "refs", "__pycache__"}
QUANT_RE = re.compile(
    r"(?:^|[-_.])((?:UD-)?(?:IQ\d(?:_[A-Z0-9]+)*|Q\d(?:_[A-Z0-9]+)*|BF16|F16|F32|MXFP4(?:_MOE)?))$", re.I)
SHARD_RE = re.compile(r"^(?P<base>.+)-(?P<n>\d{5})-of-(?P<total>\d{5})$")


def size_gb(num_bytes: int) -> float:
    return round(num_bytes / 1024 ** 3, 2)


def parse_name(filename: str) -> tuple[str, str, int | None, int | None]:
    """'Qwen3.8-27B-UD-Q4_K_M.gguf' -> ('Qwen3.8-27B', 'UD-Q4_K_M', None, None)."""
    stem = filename[:-5] if filename.lower().endswith(".gguf") else filename
    shard = total = None
    m = SHARD_RE.match(stem)
    if m:
        stem, shard, total = m["base"], int(m["n"]), int(m["total"])
    q = QUANT_RE.search(stem)
    if q:
        return stem[:q.start()].rstrip("-_.") or stem, q.group(1).upper(), shard, total
    return stem, "unknown", shard, total


def hub_repo(parts: tuple[str, ...]) -> str | None:
    """('hub', 'models--unsloth--Qwen3.8-27B-GGUF', ...) -> 'unsloth/Qwen3.8-27B-GGUF'."""
    for part in parts:
        if part.startswith("models--"):
            bits = part[len("models--"):].split("--")
            if len(bits) >= 2:
                return bits[0] + "/" + "--".join(bits[1:])
    return None


def _is_projector(name: str, meta: dict | None) -> bool:
    if name.lower().startswith("mmproj"):
        return True
    return bool(meta) and (meta.get("architecture") == "clip" or meta.get("type") == "mmproj")


def is_helper(relative_name: str) -> bool:
    """Draft / speed-up files (mtp-, dflash-, or in an MTP folder) work next to a model, not alone."""
    parts = relative_name.replace("\\", "/").lower().split("/")
    return parts[-1].startswith(("mtp-", "dflash-")) or "mtp" in parts[:-1]


def _projector_rank(path: Path) -> tuple[int, str]:
    low = path.name.lower()
    return (0 if "f16" in low and "bf16" not in low else 1 if "bf16" in low else 2, low)


def scan(models_dir: str | Path) -> dict[str, Any]:
    root = Path(models_dir)
    warnings: list[str] = []
    if not root.is_dir():
        return {"root": str(root), "models": [], "warnings": [f"Model folder not found: {root}"]}

    models_files: dict[tuple, dict] = {}   # (repo or dir, filename) -> file, newest snapshot wins
    projectors: dict[str, list[Path]] = {}  # directory -> projector files
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS]
        for fn in filenames:
            if not fn.lower().endswith(".gguf"):
                continue
            path = Path(dirpath) / fn
            try:
                st = path.stat()
            except OSError:
                warnings.append(f"Skipped unreadable file: {path}")
                continue
            meta = gguf.read_meta_cached(path)
            if _is_projector(fn, meta):
                projectors.setdefault(str(path.parent), []).append(path)
                continue
            repo = hub_repo(path.relative_to(root).parts)
            if meta is None:
                warnings.append(f"Could not read the header of {fn} (listed anyway)")
            entry = {"path": path, "dir": str(path.parent), "name": fn, "size": st.st_size,
                     "mtime": st.st_mtime, "repo": repo, "meta": meta}
            key = (repo or str(path.parent), fn)
            if key not in models_files or entry["mtime"] > models_files[key]["mtime"]:
                models_files[key] = entry

    drafts: dict[str, list[str]] = {}      # repo or folder -> draft files
    owners = {key[0] for key, e in models_files.items() if not is_helper(e["path"].relative_to(root).as_posix())}
    for key, e in list(models_files.items()):
        owner = e["repo"] or str(e["path"].parent.parent if e["path"].parent.name.lower() == "mtp" else e["path"].parent)
        if is_helper(e["path"].relative_to(root).as_posix()) and (owner in owners):
            drafts.setdefault(owner, []).append(str(e["path"]))
            del models_files[key]

    files = _assemble_shards(list(models_files.values()), warnings)
    base_counts: dict[str, set] = {}
    for f in files:
        base_counts.setdefault(f["dir"], set()).add(f["base"])

    def projector_for(f: dict) -> str | None:
        cur = Path(f["dir"])
        for _ in range(3):
            found = projectors.get(str(cur))
            if found:
                if f["repo"] or len(base_counts.get(str(cur), ())) == 1 or any(
                        f["base"].lower() in p.name.lower() for p in found):
                    return str(sorted(found, key=_projector_rank)[0])
                return None
            if cur == root or cur.parent == cur:
                break
            cur = cur.parent
        return None

    groups: dict[str, dict] = {}
    for f in sorted(files, key=lambda x: x["size"]):
        gkey = f["repo"] or f"local|{f['dir']}|{f['base']}"
        group = groups.setdefault(gkey, {"repo": f["repo"], "base": f["base"], "dir": f["dir"], "files": []})
        group["files"].append(f)

    models, used_ids = [], set()
    for group in groups.values():
        repo = group["repo"]
        if repo:
            mid, name, source = repo, re.sub(r"[-_.]GGUF$", "", repo.split("/", 1)[1], flags=re.I), "hub"
        else:
            mid, name, source = f"local/{group['base']}", group["base"], "local"
            if mid in used_ids:
                mid += "@" + Path(group["dir"]).name
        used_ids.add(mid)
        quants, seen = [], set()
        for f in group["files"]:
            q = f["quant"]
            if q in seen:
                q = f"{q}#{len(seen)}"
            seen.add(q)
            quants.append({"key": f"{mid}::{q}", "quant": q, "file": f["name"], "path": str(f["path"]),
                           "size_gb": size_gb(f["size"]), "shards": f["shards"], "mmproj": projector_for(f),
                           "helpers": sorted(drafts.get(repo or group["dir"], []))})
        meta = next((f["meta"] for f in group["files"] if f["meta"]), None) or {}
        models.append({
            "id": mid, "name": name, "source": source, "folder": group["dir"], "quants": quants,
            "vision": any(q["mmproj"] for q in quants),
            "info": {"architecture": meta.get("architecture"), "context_length": meta.get("context_length"),
                     "block_count": meta.get("block_count"), "moe": bool(meta.get("expert_count")),
                     "experts": meta.get("expert_count")},
        })
    models.sort(key=lambda m: m["name"].casefold())
    return {"root": str(root), "models": models, "warnings": warnings}


def _assemble_shards(entries: list[dict], warnings: list[str]) -> list[dict]:
    """Fill in base/quant for every file and merge split models into one logical file."""
    out, shard_sets = [], {}
    for e in entries:
        base, quant, n, total = parse_name(e["name"])
        e.update(base=base, quant=quant, shards=1)
        if n is None:
            out.append(e)
        else:
            shard_sets.setdefault((e["dir"], base, quant, total), {})[n] = e
    for (_dir, base, _quant, total), parts in shard_sets.items():
        if sorted(parts) != list(range(1, total + 1)):
            warnings.append(f"Incomplete split model {base}: found {len(parts)} of {total} parts (not listed)")
            continue
        first = dict(parts[1])
        first.update(shards=total, size=sum(p["size"] for p in parts.values()))
        out.append(first)
    return out


if __name__ == "__main__":
    print(json.dumps(scan(sys.argv[1] if len(sys.argv) > 1 else "Models"), indent=2))
