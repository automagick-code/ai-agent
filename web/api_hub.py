"""Hub API routes: search, repo info, readme, download, progress, models-dir."""
from __future__ import annotations

import platform
import shutil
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


def hub_card(app, req):
    return hf.card(str(req["query"].get("repo", "")), Path(app.base) / "cache" / "hub_cards", req["query"].get("fresh") == "1")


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


def _model_place(app, model: dict) -> tuple[list[Path], str]:
    """What deleting a model removes: its Hugging Face cache folder (models--org--name, all quants), or a folder that holds only
    this model, or else just its own files. Never anything outside the models folder."""
    root = Path(app.models_dir()).resolve()
    files = []
    for q in model.get("quants", []):
        for p in [q.get("path"), q.get("mmproj"), *(q.get("helpers") or [])]:
            if p:
                files.append(Path(str(p)).resolve())
    if not files:
        raise ValueError("Nothing to delete for this model.")
    for p in files:
        if root not in p.parents:
            raise ValueError(f"{p} is outside the models folder: not deleted.")
    cache = next((a for a in files[0].parents if a.name.startswith("models--") and root in a.parents), None)
    if cache:
        return [cache], f"the folder {cache.name} (every quant of this model)"
    folder = Path(model.get("folder") or files[0].parent).resolve()
    others = [x for m in app.get_scan()["models"] if m["id"] != model["id"] for q in m["quants"] if q.get("path")
              for x in [Path(q["path"]).resolve()] if folder == x.parent or folder in x.parents]
    if folder != root and root in folder.parents and not others:
        return [folder], f"the folder {folder.name}"
    return sorted(set(files)), f"{len(set(files))} file(s)"


def model_delete(app, req):
    """Delete a downloaded model, folders and all. The page asks first; the loaded model is refused."""
    mid = str(req["body"].get("model", ""))
    model = next((m for m in app.get_scan()["models"] if m["id"] == mid), None)
    if not model:
        raise ValueError("That model is not in the list. Rescan and try again.")
    st = app.server.status()
    if st.get("state") != "idle" and any(q["key"] == st.get("key") for q in model["quants"]):
        raise ValueError("This model is loaded. Unload it first.")
    places, what = _model_place(app, model)
    if req["body"].get("dry"):
        size = sum(p.stat().st_size for x in places for p in ([x] if x.is_file() else x.rglob("*")) if p.is_file())
        return {"what": what, "gb": round(size / 1024 ** 3, 1)}
    for p in places:
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    app.invalidate_scan()
    return {"deleted": what}


ROUTES.update({
    ("GET", "/api/hf/search"): hub_search,
    ("GET", "/api/hf/repo"): hub_repo_info,
    ("GET", "/api/hf/readme"): hub_readme,
    ("GET", "/api/hf/card"): hub_card,
    ("POST", "/api/hf/download"): hub_download,
    ("GET", "/api/hf/progress"): hub_progress,
    ("POST", "/api/hf/cancel"): hub_cancel,
    ("GET", "/api/models-dir"): models_dir_get,
    ("POST", "/api/models-dir"): models_dir_post,
    ("POST", "/api/models/delete"): model_delete,
    ("POST", "/api/pick-folder"): hub_pick_folder,
    ("POST", "/api/pick-file"): hub_pick_file,
})
