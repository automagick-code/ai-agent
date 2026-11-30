"""Search and download models from the Hugging Face Hub into the local model folder.

This is the downloader half of the app. It is deliberately separate from the
llama.cpp server: the server only loads local ``.gguf`` files from ``Models/``.
This module fetches a model (and a chosen quantization) from the Hub into an
isolated cache, then copies the resulting ``.gguf`` into ``Models/`` so the
server finds it on its next scan.

Anonymous access is used by default, so public models work without a token.
Private repos require a token to be supplied by the caller.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Optional

_HF_MODEL_URL = "https://huggingface.co/{repo_id}"


def _strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html)


def _describe_from_html(html: str) -> str:
    # og:description is a clean, ready-made summary when the card has none.
    og = re.search(r'<meta[^>]+name="og:description"[^>]+content="([^"]*)"', html)
    if og:
        return og.group(1).strip()
    desc = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]*)"', html)
    if desc:
        return desc.group(1).strip()
    # The model card body: first paragraph of the <prose> region.
    prose = re.search(r'<div[^>]+class="[^"]*prose[^"]*"[^>]*>(.*?)</div>\s*</div>', html, re.S)
    if prose:
        first = re.search(r"<p[^>]*>([\s\S]{0,900})</p>", prose.group(1))
        if first:
            text = _strip_tags(first.group(1)).strip()
            if len(text.split()) > 3:
                return text
    return ""

try:
    from huggingface_hub import HfApi, snapshot_download
except Exception:  # pragma: no cover - dependency is installed, but stay defensive
    HfApi = None
    snapshot_download = None


class HubDownloadError(ValueError):
    """A download or metadata problem the caller should surface to the user."""


class HubDownloader:
    """Search the Hub, read a model card, and download a quant to the local folder."""

    def __init__(self, models_dir: str | Path, cache_dir: str | Path) -> None:
        self.models_dir = Path(models_dir).expanduser().resolve()
        self.cache_dir = Path(cache_dir).expanduser().resolve()
        if not self.models_dir.is_dir():
            raise HubDownloadError(f"The model folder does not exist: {self.models_dir}")
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ search

    def search(self, query: str, limit: int = 25) -> list[dict[str, Any]]:
        """Return Hub model search results with a parsed quantization list."""
        if not query or not query.strip():
            return []
        query = query.strip()
        if limit <= 0:
            limit = 25
        try:
            api = HfApi()
            models = api.list_models(search=query, limit=limit, full=True)
        except Exception as exc:  # noqa: BLE001 - a search failure reports cleanly
            raise HubDownloadError(f"Hub search failed: {exc}") from exc
        results: list[dict[str, Any]] = []
        for model in models:
            card = _extract_card(model)
            quant_list = card.get("quantization") or []
            if isinstance(quant_list, str):
                quant_list = [quant_list]
            if not isinstance(quant_list, list):
                quant_list = []
            results.append({
                "repo_id": getattr(model, "id", ""),
                "name": getattr(model, "id", ""),
                "author": _author_for(model),
                "description": card.get("model_name") or card.get("library_name") or "",
                "downloads": getattr(model, "downloads", 0) or 0,
                "likes": getattr(model, "likes", 0) or 0,
                "tags": [t for t in (getattr(model, "tags", []) or []) if t != "transformers"],
                "quantizations": _dedupe(quant_list),
            })
        results.sort(key=lambda item: (-item["downloads"], item["repo_id"]))
        return results

    # ------------------------------------------------------------- model detail

    def _page_url(self, repo_id: str) -> str:
        return _HF_MODEL_URL.format(repo_id=repo_id)

    def _fetch_page(self, repo_id: str, timeout: float = 20.0) -> str:
        url = self._page_url(repo_id)
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout
            ) as response:
                return response.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - description failure must not break model_info
            return ""

    def _synthesize(self, repo_id: str) -> str:
        normalized = repo_id.split("/", 1)[-1]
        return f"GGUF quantization of {normalized}."

    def model_info(self, repo_id: str, revision: Optional[str] = None) -> dict[str, Any]:
        """Read a model card and list the GGUF files the repo publishes."""
        repo_id = (repo_id or "").strip()
        if not repo_id:
            raise HubDownloadError("No model was selected.")
        try:
            api = HfApi()
            info = api.model_info(repo_id, revision=revision or None, files_metadata=True)
        except Exception as exc:  # noqa: BLE001
            raise HubDownloadError(f"Could not read '{repo_id}': {exc}") from exc
        card = _extract_card(info)
        description = (
            card.get("model_name")
            or card.get("library_name")
            or card.get("card_name")
            or card.get("card_description")
        )
        if not description:
            html = self._fetch_page(repo_id)
            description = _describe_from_html(html)
        if not description:
            description = self._synthesize(repo_id)
        siblings = getattr(info, "siblings", None) or []
        gguf_files = [s for s in siblings if getattr(s, "rfilename", "").lower().endswith(".gguf")]
        gguf_files = sorted(gguf_files, key=lambda s: getattr(s, "rfilename", ""))
        # Prefer the card's declared quantizations; fall back to what is on disk.
        card_quant = card.get("quantization") or []
        if isinstance(card_quant, str):
            card_quant = [card_quant]
        if not isinstance(card_quant, list) or not card_quant:
            card_quant = [f.rsplit('.', 1)[0] for f in (s.rfilename for s in gguf_files) if "." in f]
        return {
            "repo_id": repo_id,
            "revision": getattr(info, "sha", revision),
            "author": _author_for(info),
            "description": description,
            "cardData": card,
            "quantizations": _dedupe(list(card_quant)),
            "gguf_files": [{"filename": s.rfilename, "size_gb": _size_gb(getattr(s, "size", 0))} for s in gguf_files],
        }

    # ---------------------------------------------------------------- download

    def download(self, repo_id: str, quant: Optional[str] = None, revision: Optional[str] = None) -> dict[str, Any]:
        """Download a model/quant into the cache and copy the GGUF to the model folder."""
        repo_id = (repo_id or "").strip()
        if not repo_id:
            raise HubDownloadError("No model was selected.")
        target_glob = f"*{quant}.gguf" if quant else "*.gguf"
        local_gguf = self._fetch(repo_id, target_glob, revision)
        if not local_gguf:
            raise HubDownloadError(f"No '{target_glob}' was found in {repo_id}.")
        # Copy into the model folder so the llama.cpp server loads it.
        dest = self._copy_to_models(local_gguf)
        return {"repo_id": repo_id, "quant": quant, "revision": getattr(self, "_revision", revision), "local_path": str(dest)}

    def progress(self, repo_id: str, quant: Optional[str], revision: Optional[str]) -> dict[str, Any]:
        """Return a size-based progress readout for a repo/quant being downloaded."""
        repo_id = (repo_id or "").strip()
        target_glob = f"*{quant}.gguf" if quant else "*.gguf"
        dest = self.cache_dir / (repo_id.replace("/", "__") or "model")
        dest.mkdir(parents=True, exist_ok=True)
        target = next((p for p in dest.rglob(target_glob)), None)
        if target is None:
            return {"state": "queued", "bytes": 0, "total": 0}
        total = target.stat().st_size
        expected = self._expected_size(repo_id, quant, revision)
        if expected and expected > 0:
            done = min(total, expected)
            return {"state": "downloading", "bytes": done, "total": expected, "percent": round(done / expected * 100, 1)}
        return {"state": "downloading", "bytes": total, "total": total, "percent": 100.0}

    def _expected_size(self, repo_id: str, quant: Optional[str], revision: Optional[str]) -> int:
        try:
            api = HfApi()
            info = api.model_info(repo_id, revision=revision or None, files_metadata=True)
            siblings = getattr(info, "siblings", None) or []
            for s in siblings:
                rfilename = getattr(s, "rfilename", "") or ""
                if quant and rfilename != f"{quant}.gguf":
                    continue
                if not quant and rfilename.lower().endswith(".gguf"):
                    return int(getattr(s, "size", 0) or 0)
        except Exception:  # noqa: BLE001 - progress is best-effort
            return 0
        return 0

    def _fetch(self, repo_id: str, target_glob: str, revision: Optional[str]) -> Optional[Path]:
        self._revision = revision
        dest = self.cache_dir / (repo_id.replace("/", "__") or "model")
        dest.mkdir(parents=True, exist_ok=True)
        try:
            existing = next((p for p in dest.glob(target_glob)), None)
        except OSError:
            existing = None
        if existing is not None:
            return existing
        try:
            snapshot_download(
                repo_id=repo_id,
                revision=revision,
                allow_patterns=[target_glob],
                cache_dir=str(dest),
                force_download=False,
            )
        except Exception as exc:  # noqa: BLE001
            raise HubDownloadError(f"Download of '{repo_id}' failed: {exc}") from exc
        found = sorted(dest.rglob(target_glob))
        if not found:
            return None
        return found[0]

    def _copy_to_models(self, source: Path) -> Path:
        name = source.name
        dest = self.models_dir / name
        if dest.exists():
            return dest
        shutil.copyfile(source, dest)
        return dest


# ---------------------------------------------------------------- helpers

def _extract_card(model: Any) -> dict[str, Any]:
    card = getattr(model, "cardData", None)
    if card is None:
        return {}
    if not isinstance(card, dict):
        return {}
    return card


def _author_for(model: Any) -> str:
    try:
        return str(getattr(model, "author", "") or "")
    except Exception:  # noqa: BLE001
        return ""


def _dedupe(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _size_gb(size: Any) -> float:
    try:
        return round(int(size) / (1024 ** 3), 3)
    except (TypeError, ValueError):
        return 0.0


# ----------------------------------------------------------------- async API

class HubDownloadAPI:
    """Async, event-loop-safe wrapper for the HTTP endpoints the GUI calls."""

    def __init__(self, downloader: HubDownloader) -> None:
        self.downloader = downloader
        self._running: dict[str, threading.Thread] = {}

    def run_download(self, repo_id: str, quant: Optional[str], revision: Optional[str]) -> dict[str, Any]:
        """Start a download in a background thread and return its progress channel."""
        key = f"hub-{uuid.uuid4().hex}"
        channel: dict[str, Any] = {"channel": key, "state": "queued", "progress": 0.0, "percent": 0.0}
        thread = threading.Thread(
            target=self._worker,
            args=(key, repo_id, quant, revision, channel),
            daemon=True,
            name=f"hub-download-{key}",
        )
        thread.start()
        self._running[key] = thread
        return channel

    def _worker(self, key: str, repo_id: str, quant: str | None, revision: str | None, channel: dict[str, Any]) -> None:
        channel["state"] = "downloading"
        local_path = ""
        try:
            local_path = self.downloader.download(repo_id, quant, revision)
            channel["state"] = "done"
            channel["local_path"] = local_path.get("local_path", "")
        except HubDownloadError as exc:
            channel["state"] = "error"
            channel["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - keep the event loop alive
            channel["state"] = "error"
            channel["error"] = str(exc)
        channel["state"] = "finished"
        self._running.pop(key, None)

    def poll(self, key: str) -> dict[str, Any]:
        """Return the current progress channel for a started download."""
        thread = self._running.get(key)
        if thread is None:
            return {"state": "finished", "progress": 1.0, "percent": 100.0}
        channel: dict[str, Any] = self._running[key]
        if thread.is_alive():
            return {"state": "downloading", **channel}
        return channel


def _http_get_json(url: str, timeout: float = 20.0) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _http_post_json(url: str, payload: dict[str, Any], timeout: float = 30.0) -> Any:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))
