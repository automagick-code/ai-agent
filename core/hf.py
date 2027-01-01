"""Hugging Face: search, list a repo's quants, read the model card, download into the cache layout.

Standard library only. BASE is a variable so tests can point it at a fake server.
"""
from __future__ import annotations

import http.client
import json
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .file_labels import labels, repo_name
from .scanner import parse_name, is_helper

BASE = "https://huggingface.co"
TRIES, PAUSE = 6, 1
STALLS, LONGEST = 40, 120                            # a download goes on where it stopped: so often without a new byte in between, and so many seconds of rest at most
REPO_RE = re.compile(r"^[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*$")


def _open(url: str, headers: dict | None = None):
    request = urllib.request.Request(url, headers={"User-Agent": "local-agent", **(headers or {})})
    for n in range(TRIES):
        try:
            return urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and n < TRIES - 1:
                time.sleep(PAUSE * (n + 1))
                continue
            why = "needs a login (gated model)" if exc.code in (401, 403) else f"HTTP {exc.code}"
            raise ValueError(f"Hugging Face: {why}") from exc
        except (OSError, http.client.HTTPException) as exc:      # "forcibly closed by the remote host" (his PC, 12-27): the next try mostly works
            if n == TRIES - 1:
                raise ValueError(f"Hugging Face did not answer, {TRIES} tries. Try again in a minute. ({exc})") from exc
            time.sleep(PAUSE * 2 ** n)                # 1, 2, 4, 8, 16: when it hangs up it mostly means "slower"


LOST = re.compile(r"did not answer|stopped early|forcibly closed|timed? ?out|reset|refused|unreachable|getaddrinfo|ssl|eof occurred|incomplete|remote end closed|hung up|HTTP (?:429|5\d\d)", re.I)


def lost(said: str) -> bool:
    """Was it only the line to Hugging Face, and not the model?"""
    return bool(LOST.search(said or ""))


def _check(repo: str) -> str:
    if not REPO_RE.match(repo or "") or ".." in repo or "--" in repo:
        raise ValueError("That is not a valid model name.")
    return repo


def search(text: str) -> list[dict]:
    query = urllib.parse.urlencode({"search": text, "filter": "gguf", "sort": "downloads", "limit": 30})
    with _open(f"{BASE}/api/models?{query}") as r:
        return [{"repo": m["id"], "downloads": m.get("downloads", 0)} for m in json.load(r)]


def _named(sets: dict[tuple, list], repo: str) -> list[tuple[str, list]]:
    """[(label, files)], no label twice: a download is asked for by it."""
    by: dict[str, list] = {}
    for key in sets:
        by.setdefault(key[0], []).append(key)
    bases, out, seen = [repo_name(repo), *(k[1] for k in sets if k[0] != "unknown")], [], set()
    for quant, keys in by.items():
        if quant == "unknown":
            names = [name or k[1] for name, k in zip(labels([k[1] for k in keys], bases), keys)]
        elif len(keys) > 1:                           # the same size of two different files
            parts = labels([k[1] for k in keys], []) if len({k[1] for k in keys}) == len(keys) else [k[3].removesuffix(".gguf") for k in keys]
            names = [f"{quant} {part}" for part in parts]
        else:
            names = [quant]
        for name, key in zip(names, keys):
            label = name if name not in seen else f"{name} {key[3]}"
            seen.add(label)
            out.append((label, sets[key]))
    return out


def repo_info(repo: str) -> dict:
    """{repo, sha, quants: [{quant, files: [{name, size}], size}], mmproj: {name, size} | None}."""
    with _open(f"{BASE}/api/models/{_check(repo)}?blobs=true") as r:
        data = json.load(r)
    sets: dict[tuple, list] = {}                      # one entry for each file; only the parts of a split model stay together
    projectors, helpers = [], []
    for item in data.get("siblings", []):
        name, size = item.get("rfilename", ""), item.get("size") or 0
        if not name.lower().endswith(".gguf") or ".." in name or name.startswith("/") or "\\" in name or ":" in name:
            continue
        leaf = name.rsplit("/", 1)[-1]
        if leaf.lower().startswith("mmproj"):
            projectors.append({"name": name, "size": size})
        elif is_helper(name):
            helpers.append({"quant": "draft helper: " + leaf[:-5], "files": [{"name": name, "size": size}], "size": size,
                            "helper": True})
        else:
            base, quant, _n, total = parse_name(leaf)
            sets.setdefault((quant, base, total, name.rpartition("/")[0] if total else name), []).append({"name": name, "size": size})
    projectors.sort(key=lambda p: (0 if re.search(r"(?<!B)F16", p["name"], re.I) else 1, p["name"]))
    rows = [{"quant": q, "files": sorted(f, key=lambda x: x["name"]), "size": sum(x["size"] for x in f)}
            for q, f in _named(sets, repo)]
    facts = {"downloads": data.get("downloads") or 0, "likes": data.get("likes") or 0, "changed": str(data.get("lastModified") or "")[:10], "license": next((t[8:] for t in data.get("tags") or [] if t.startswith("license:")), ""),
             "kind": str(data.get("pipeline_tag") or "").replace("-", " "), "arch": str((data.get("gguf") or {}).get("architecture") or ""), "context": (data.get("gguf") or {}).get("context_length") or 0, "params": (data.get("gguf") or {}).get("total") or 0}
    return {"repo": repo, "facts": facts, "sha": data.get("sha") or "main", "quants": sorted(rows, key=lambda x: x["size"]) + sorted(helpers, key=lambda x: x["size"]),
            "mmproj": projectors[0] if projectors else None}


def readme(repo: str) -> str:
    with _open(f"{BASE}/{_check(repo)}/raw/main/README.md") as r:
        return r.read(200_000).decode("utf-8", "replace")


def bases(repo: str) -> dict:
    """{base: [the models it was made from], relation}, as Hugging Face itself has it: the card data, else the tags (base_model:quantized:x/y)."""
    with _open(f"{BASE}/api/models/{_check(repo)}") as r:
        data = json.load(r)
    info = data.get("cardData") if isinstance(data.get("cardData"), dict) else {}
    said = info.get("base_model") or []
    tags = [t.split(":")[1:] for t in data.get("tags") or [] if str(t).startswith("base_model:")]
    names = [*(said if isinstance(said, list) else [said]), *(t[-1] for t in tags)]
    return {"base": list(dict.fromkeys(n for n in map(str, names) if REPO_RE.match(n))), "relation": str(info.get("base_model_relation") or next((t[0] for t in tags if len(t) > 1), ""))}


def card(repo: str, cache: Path, fresh: bool = False) -> dict:
    """What the page of a model needs: repo_info and the description. What was read before is shown at once ("old": it is more than a day old, ask again with fresh); without internet it stays."""
    file = Path(cache) / (_check(repo).replace("/", "--") + ".json")
    try:
        kept = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = None
    if kept and not fresh:
        return {**kept, "old": time.time() - kept["at"] > 86400 or not kept["text"] or any(q["quant"] == "unknown" for q in kept["quants"])}
    info = repo_info(repo)
    try:
        text = readme(repo)
    except ValueError as exc:
        if "HTTP 404" not in str(exc):                # it did not come: that is no "No description", and it is not kept as one (12-27)
            if kept:
                return {**kept, "old": False}
            return {**info, "text": "", "missed": str(exc), "at": time.time(), "old": False}
        text = ""                                     # a model without a description
    got = {**info, "text": text, "at": time.time(), "old": False}
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(got), encoding="utf-8")
    return got


def snapshot_dir(models_dir: Path, repo: str, sha: str) -> Path:
    root = models_dir / "hub" if (models_dir / "hub").is_dir() else models_dir
    return root / ("models--" + _check(repo).replace("/", "--")) / "snapshots" / sha


class Download:
    """One download at a time. Files are written as .part and renamed only when ALL are complete."""

    def __init__(self) -> None:
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self.status = {"state": "idle", "repo": "", "quant": "", "done": 0, "total": 0, "error": ""}

    def start(self, models_dir: Path, repo: str, quant: str, folder: Path | None = None) -> None:
        """folder: somewhere else than the usual place (web/model_renew.py)."""
        if self._thread and self._thread.is_alive():
            raise ValueError("A download is already running.")
        info = repo_info(repo)
        row = next((q for q in info["quants"] if q["quant"] == quant), None)
        if not row:
            raise ValueError("That quant is not in this repository.")
        files = row["files"] + ([info["mmproj"]] if info["mmproj"] and not row.get("helper") else [])
        folder = folder or snapshot_dir(models_dir, repo, info["sha"])
        folder.mkdir(parents=True, exist_ok=True)
        total = sum(f["size"] for f in files)
        have = sum(p.stat().st_size for f in files for p in (folder / f["name"], folder / (f["name"] + ".part"))
                   if p.is_file())
        if shutil.disk_usage(folder).free < total - have:
            raise ValueError("Not enough free disk space.")
        self._cancel.clear()
        self.status = {"state": "running", "repo": repo, "quant": quant, "done": 0, "total": total, "error": ""}
        self._thread = threading.Thread(target=self._run, args=(repo, info["sha"], files, folder), daemon=True)
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()

    def wait(self, timeout: float = 30) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _run(self, repo: str, sha: str, files: list, folder: Path) -> None:
        try:
            for f in files:
                self._whole(f"{BASE}/{repo}/resolve/{sha}/{urllib.parse.quote(f['name'])}", folder / f["name"], f["size"])
                if self._cancel.is_set():
                    self.status["state"] = "cancelled"     # the .part file stays, so it can resume
                    return
            for f in files:
                part = folder / (f["name"] + ".part")
                if part.is_file():
                    part.replace(folder / f["name"])
            self.status["state"] = "done"
        except (ValueError, OSError) as exc:
            self.status.update(state="error", error=str(exc))

    def _whole(self, url: str, final: Path, size: int) -> None:
        """One file, until it is here. 12-31 22:21: Hugging Face hung up once in the middle of 14 GB, and the model counted as failed for good."""
        before, rest = self.status["done"], 0
        part = final.with_name(final.name + ".part")
        have = lambda: part.stat().st_size if part.is_file() else 0      # noqa: E731
        while True:
            at, self.status["done"] = have(), before
            try:
                return self._file(url, final, size)
            except (ValueError, OSError, http.client.HTTPException) as exc:
                if not lost(str(exc)) and not isinstance(exc, (OSError, http.client.HTTPException)) or getattr(exc, "errno", None) == 28:      # 28: the disk is full
                    raise
                rest = 0 if have() > at else rest + 1
                if rest >= STALLS:
                    raise ValueError(f"Hugging Face did not answer for a long time. ({exc})") from exc
                self.status["error"] = "Hugging Face hung up, it goes on by itself"
                if self._cancel.wait(min(LONGEST, PAUSE * 5 * (rest + 1))):
                    return

    def _file(self, url: str, final: Path, size: int) -> None:
        if final.is_file() and final.stat().st_size == size:
            self.status["done"] += size
            return
        final.parent.mkdir(parents=True, exist_ok=True)
        part = final.with_name(final.name + ".part")
        have = part.stat().st_size if part.is_file() else 0
        if size and have >= size:
            if have == size:
                self.status["done"] += size
                return
            have = 0
        with _open(url, {"Range": f"bytes={have}-"} if have else None) as response:
            if have and response.status != 206:
                have = 0
            self.status["done"] += have
            with part.open("ab" if have else "wb") as out:
                while not self._cancel.is_set() and (chunk := response.read(1 << 20)):
                    out.write(chunk)
                    have += len(chunk)
                    self.status["done"] += len(chunk)
                    self.status["error"] = ""
        if size and have != size and not self._cancel.is_set():
            raise ValueError("The download stopped early. Press download again to resume.")
