"""Hub API routes: search, repo info, readme, download, progress, models-dir."""
from __future__ import annotations

import platform
import subprocess
from pathlib import Path

from core import hf

ROUTES = {}


def _is_installed(app, repo: str, quant_name: str) -> bool:
    """Check if a quant for this repo is already scanned locally."""
    scan = app.get_scan()
    for model in scan.get("models", []):
        if model["id"] == repo:
            for q in model["quants"]:
                key = q["key"]
                # key format is "repo::quant_name"
                if "::" in key and key.rsplit("::", 1)[-1] == quant_name:
                    return True
    return False


def hub_search(app, req):
    q = str(req["query"].get("q", ""))
    return {"results": hf.search(q)}


def hub_repo_info(app, req):
    repo = str(req["query"].get("repo", ""))
    info = hf.repo_info(repo)
    for quant in info["quants"]:
        quant["installed"] = _is_installed(app, repo, quant["quant"])
    return info


def hub_readme(app, req):
    repo = str(req["query"].get("repo", ""))
    return {"text": hf.readme(repo)}


def hub_download(app, req):
    body = req.get("body", {})
    repo = str(body.get("repo", ""))
    quant = str(body.get("quant", ""))
    if not repo or not quant:
        raise ValueError("repo and quant are required")
    app.downloader.start(app.models_dir(), repo, quant)
    return app.downloader.status


def hub_progress(app, req):
    st = app.downloader.status
    if st["state"] == "done":
        app.invalidate_scan()
    return st


def hub_cancel(app, req):
    app.downloader.cancel()
    return app.downloader.status


def models_dir_get(app, req):
    return {"path": str(app.models_dir())}


def models_dir_post(app, req):
    body = req.get("body", {})
    path = str(body.get("path", "")).strip()
    if not path or not Path(path).is_dir():
        raise ValueError("Path is required and must be an existing folder.")
    app.settings.update(models_dir=path)
    app.invalidate_scan()
    return {"path": str(app.models_dir())}


def hub_pick_folder(app, req):
    return _pick("System.Windows.Forms.FolderBrowserDialog", "SelectedPath", "Folder selection was cancelled.")


def hub_pick_file(app, req):
    return _pick("System.Windows.Forms.OpenFileDialog", "FileName", "File selection was cancelled.")


def _pick(dialog: str, result: str, cancelled: str):
    if platform.system() != "Windows":
        raise ValueError("Type the path instead")
    script = ("Add-Type -AssemblyName System.Windows.Forms;"
              f"$d = New-Object {dialog};"
              "if ($d.ShowDialog() -eq 'OK') { [Console]::OutputEncoding = [Text.Encoding]::UTF8; $d." + result + " }")
    out = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script],
                         capture_output=True, encoding="utf-8", timeout=600,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    if not out.stdout.strip():
        raise ValueError(cancelled)
    return {"path": out.stdout.strip()}


ROUTES.update({
    ("GET", "/api/hf/search"): hub_search,
    ("GET", "/api/hf/repo"): hub_repo_info,
    ("GET", "/api/hf/readme"): hub_readme,
    ("POST", "/api/hf/download"): hub_download,
    ("GET", "/api/hf/progress"): hub_progress,
    ("POST", "/api/hf/cancel"): hub_cancel,
    ("GET", "/api/models-dir"): models_dir_get,
    ("POST", "/api/models-dir"): models_dir_post,
    ("POST", "/api/pick-folder"): hub_pick_folder,
    ("POST", "/api/pick-file"): hub_pick_file,
})
