"""IS THERE SOMETHING NEWER for a model he has (his word 12-28 21:49)? (a) Its maker has put up the very same file again, better made ("redownload for the improvements"). (b) A newer version of the same family that fits this PC.
Only looks and compares: the fingerprint Hugging Face gives for each file against the one of the file here. A fingerprint of 20 GB takes a minute or two, so it is made once for each file, in the background, and only when the size does not say it already.
Kept in config/model_news.json. Fetching, testing and switching: web/model_renew.py."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import hf, race_chance, race_pick
from .scanner import SHARD_RE
from .store import JsonStore

CHUNK = 4 << 20
OID = re.compile(r"[0-9a-f]{64}")
_SAID = re.compile(r"re-?upload|re-?download|\bupdated?\b|\bfix(?:ed|es)?\b|changelog|improve[ds]?\b|improvements?\b|new (?:quant|version|chat template)", re.I)
_DAY = re.compile(r"\b20\d\d-\d\d-\d\d\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2}\b|\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", re.I)


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "model_news.json", {"looked": 0, "said": "", "hashes": {}, "rows": {}, "no": {}, "told": []})


def put(base, key: str, **more) -> None:
    store(base).change(lambda d: {"rows": {**d["rows"], key: {**(d["rows"].get(key) or {}), **more}}})


def drop(base, key: str, no: bool = False) -> None:
    """no: this very file is not offered again."""
    def do(d: dict) -> dict:
        row = d["rows"].get(key) or {}
        return {"rows": {k: v for k, v in d["rows"].items() if k != key}, "no": {**d["no"], key: [*d["no"].get(key, []), row["oid"]][-10:]} if no and row.get("oid") else d["no"]}
    store(base).change(do)


# ---------- the same file, made again ----------
def parts(path) -> list[Path]:
    """The file, or all parts of a model in several files."""
    p = Path(path)
    m = SHARD_RE.match(p.stem)
    return sorted(x for x in p.parent.glob("*.gguf") if (o := SHARD_RE.match(x.stem)) and (o["base"], o["total"]) == (m["base"], m["total"])) if m else [p]


def inside(path: Path) -> tuple[str, str] | None:
    """(name of the version, name in the repository) of a file in the folders of Hugging Face."""
    at = next((n for n, x in enumerate(path.parts) if x == "snapshots"), 0)
    return (path.parts[at + 1], "/".join(path.parts[at + 2:])) if at and len(path.parts) > at + 2 else None


def there(repo: str) -> dict:
    """{"sha", "files": {name: {"size", "oid"}}} as the page has it now."""
    with hf._open(f"{hf.BASE}/api/models/{hf._check(repo)}?blobs=true") as r:
        data = json.load(r)
    out = {}
    for x in data.get("siblings") or []:
        lfs = x.get("lfs") if isinstance(x.get("lfs"), dict) else {}
        oid = str(lfs.get("sha256") or lfs.get("oid") or "").removeprefix("sha256:")
        if str(x.get("rfilename", "")).lower().endswith(".gguf"):
            out[x["rfilename"]] = {"size": lfs.get("size") or x.get("size") or 0, "oid": oid if OID.fullmatch(oid) else ""}
    return {"sha": str(data.get("sha") or ""), "files": out}


def _mark(p: Path) -> str:
    st = p.stat()
    return f"{p}|{st.st_size}|{st.st_mtime_ns}"


def knows(base, path: Path, oid: str) -> None:
    store(base).change(lambda d: {"hashes": dict(list({**d["hashes"], _mark(path): oid}.items())[-200:])})


def fingerprint(base, path: Path, rest=lambda: None) -> str:
    """Made once and kept. rest(): called between two pieces; it waits while he works, or raises to stop."""
    if path.is_symlink() and OID.fullmatch(path.resolve().name):      # the program of Hugging Face names its files so
        return path.resolve().name
    if (kept := store(base).load()["hashes"].get(_mark(path))):
        return kept
    h = hashlib.sha256()
    with path.open("rb") as f:
        while piece := f.read(CHUNK):
            h.update(piece)
            rest()
    knows(base, path, h.hexdigest())
    return h.hexdigest()


def changed(base, path, page: dict, rest=lambda: None) -> dict | None:
    """{"name", "oid", "gb"} when the page has another file under the same name now. None = the same, or it can not be said."""
    all_ = parts(path)
    for p in all_:
        at = inside(p)
        now = page["files"].get(at[1]) if at else None
        if not now or at[0] == page["sha"]:
            return None
        if now["size"] and now["size"] != p.stat().st_size or now["oid"] and now["oid"] != fingerprint(base, p, rest):
            names = [inside(x)[1] for x in all_]
            return {"name": at[1], "oid": now["oid"] or f"{page['sha']}:{now['size']}", "gb": round(sum(page["files"].get(n, {}).get("size", 0) for n in names) / 1e9, 1)}
    return None


def about(repo: str, name: str) -> dict:
    """When the file was changed, and what is said about it: {"date", "title", "said": [lines of the page]}. Empty = the page says nothing."""
    out = {"date": "", "title": "", "said": []}
    folder = f"/{name.rpartition('/')[0]}" if "/" in name else ""
    try:
        with hf._open(f"{hf.BASE}/api/models/{hf._check(repo)}/tree/main{folder}?expand=true") as r:
            row = next((x for x in json.load(r) if x.get("path") == name), {})
        last = row.get("lastCommit") or {}
        out.update(date=str(last.get("date") or "")[:10], title=str(last.get("title") or "")[:120])
    except (ValueError, OSError, AttributeError, TypeError):
        pass
    try:
        lines = [re.sub(r"<[^>]+>|\]\([^)]*\)|[*_#`>|\[]", "", x).strip(" -") for x in hf.readme(repo).split("\n") if _SAID.search(x)]
        lines = [x[:240] for x in lines if 15 < len(x) < 600]
        out["said"] = sorted(lines, key=lambda x: not _DAY.search(x))[:3]
    except (ValueError, OSError):
        pass
    return out


# ---------- a newer version of the family ----------
def newer(name: str, repo: str, have: set[str], card: float, ram: float) -> dict | None:
    """The newest version of the same family that fits, as a line for the race. have: families he has or has tested."""
    mine = race_chance.generation(name)
    if not mine:
        return None
    rows = []
    for m in race_pick._list(search=mine[0], filter="gguf", sort="createdAt", limit=60):
        gen, base = race_chance.generation(race_chance.name_of(m["id"])), next((t.split(":")[-1] for t in m.get("tags") or [] if str(t).startswith("base_model:")), "")
        if not gen or gen[0] != mine[0] or gen[1] <= mine[1] or race_pick.ODD.search(m["id"].rsplit("/", 1)[-1]) or {race_pick.family(m["id"]), race_pick.family(base)} & have:
            continue
        if m["id"].split("/")[0].lower() in race_pick.MAKERS or m["id"].split("/")[0].lower() == repo.split("/")[0].lower():
            rows.append((gen[1], str(m.get("createdAt") or "")[:10], {"repo": m["id"], "base": base, "made": str(m.get("createdAt") or "")[:10], "downloads": m.get("downloads") or 0}))
    for _gen, _made, f in sorted(rows, key=lambda x: x[:2], reverse=True)[:5]:
        got = race_pick.look_all(f, card, ram, False, True)
        if got["quant"]:
            return {**f, **got}
    return None


def looked(base, said: str = "", soon: bool = False) -> None:
    store(base).update(looked=time.time() - (86400 - 3600 if soon else 0), said=said)
